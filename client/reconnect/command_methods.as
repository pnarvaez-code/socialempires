      // One packet remains in flight until the server explicitly confirms it.
      // URLLoader retries live here so Flash Player and Ruffle share the policy.
      private var packetNumber:Number = 0;
      private var packetStatus:int = 0;
      private var packetTimeout:Timer;
      private var packetRetry:Timer;
      private var halted:Boolean = false;

      private static function retryDelay(attempt:Number):Number
      {
         var ceiling:Number = Math.min(30000, 1000 * Math.pow(2, Math.min(attempt - 1, 5)));
         return ceiling * (0.75 + Math.random() * 0.25);
      }

      private static function isPermanentStatus(status:int):Boolean
      {
         return status >= 400 && status < 500 && status != 408 && status != 425 && status != 429;
      }

      private function notifyConnection(state:String, code:String = ""):void
      {
         if(!ExternalInterface.available) return;
         try { ExternalInterface.call("flashSaveState", state, code); }
         catch(error:Error) { }
      }

      public function getInfo(path:String, variables:URLVariables, complete:Function):*
      {
         var manager:CommandManager = this;
         var urlRequest:URLRequest = new URLRequest(this.getURLWithUserID(path));
         if(variables != null) urlRequest.data = variables;
         urlRequest.method = URLRequestMethod.POST;
         var loader:URLLoader;
         var timeout:Timer;
         var status:int;
         var tries:Number = 0;
         var send:Function;
         var retry:Function;
         var finish:Function;
         var failed:Function;
         var headers:Function;
         var release:Function = function():void {
            if(timeout != null) timeout.stop();
            if(loader == null) return;
            loader.removeEventListener(Event.COMPLETE, finish);
            loader.removeEventListener(IOErrorEvent.IO_ERROR, failed);
            loader.removeEventListener(SecurityErrorEvent.SECURITY_ERROR, failed);
            loader.removeEventListener(HTTPStatusEvent.HTTP_STATUS, headers);
         };
         headers = function(event:HTTPStatusEvent):void {
            if(event.status > 0) status = event.status;
         };
         retry = function():void {
            release();
            try { loader.close(); } catch(error:Error) { }
            if(isPermanentStatus(status)) {
               StageBlocker.unlock();
               manager.notifyConnection("blocked", "http_" + status);
               return;
            }
            manager.notifyConnection("retry");
            var timer:Timer = new Timer(retryDelay(tries), 1);
            timer.addEventListener(TimerEvent.TIMER, function(event:TimerEvent):void { send(); });
            timer.start();
         };
         finish = function(event:Event):void {
            var start:String = String(loader.data).substr(0, 80).replace(/^\s+/, "");
            if(status >= 400 || (start.charAt(0) != "{" && !/^[0-9a-fA-F]{64};/.test(start))) {
               retry();
               return;
            }
            release();
            manager.notifyConnection("connected");
            try { complete(event); }
            catch(error:Error) {
               StageBlocker.unlock();
               manager.notifyConnection("blocked", "invalid_game_state");
            }
         };
         failed = function(event:Event):void { retry(); };
         send = function():void {
            tries++;
            status = 0;
            loader = new URLLoader();
            loader.addEventListener(Event.COMPLETE, finish);
            loader.addEventListener(IOErrorEvent.IO_ERROR, failed);
            loader.addEventListener(SecurityErrorEvent.SECURITY_ERROR, failed);
            loader.addEventListener(HTTPStatusEvent.HTTP_STATUS, headers);
            timeout = new Timer(20000, 1);
            timeout.addEventListener(TimerEvent.TIMER, failed);
            timeout.start();
            try { loader.load(urlRequest); } catch(error:Error) { retry(); }
         };
         StageBlocker.instance.resetText();
         StageBlocker.lock();
         send();
      }

      public function ioErrorHandler(event:*):* { }

      public function getCommandData():String
      {
         return com.adobe.serialization.json.JSON.encode(this.commands);
      }

      public function hasQueuedCommands():Boolean
      {
         return this.commands.length > 0 || this.currentPacket != null;
      }

      public function get commandQueueLength():int
      {
         return this.commands.length;
      }

      public function lock():void { this.locked = true; }
      public function unlock():void { this.locked = false; }

      public function sendCommands(event:TimerEvent = null):*
      {
         if(this.locked || this.halted || this.currentPacket != null) return;
         if(!this.phpsessid) {
            this.showErrorSync(ERROR_UNKNOWN);
            return;
         }
         if(!this.commands.length) {
            this.tryCallback();
            return;
         }
         // Limit each write so a long offline queue drains in order.
         var batch:Array = this.commands.splice(0, 100);
         this.currentPacket = new CommandPacket(this.nextCommandNumber, batch);
         this.nextCommandNumber += batch.length;
         this.packetNumber++;
         this.sendPacket(this.currentPacket);
      }

      public function sendPacket(packet:CommandPacket):void
      {
         if(this.halted || packet == null || packet != this.currentPacket) return;
         this.packetStatus = 0;
         packet.tries++;
         packet.timestamp = new Date().getTime();
         packet.ioError = false;
         var urlRequest:URLRequest = new URLRequest(this.getURLWithUserID());
         var data:URLVariables = new URLVariables();
         data.data = Crypto.constructHashAndPayload(com.adobe.serialization.json.JSON.encode({
            "first_number": packet.firstNumber,
            "commands": packet.commands,
            "tries": packet.tries,
            "accessToken": Base.Player.accessToken,
            "publishActions": Base.Player.publishActions ? "1" : "0",
            "ts": Base.Main.clientTimestamp()
         }));
         data.client_id = Base.Main.clientId;
         data.packet_number = this.packetNumber;
         urlRequest.data = data;
         urlRequest.method = URLRequestMethod.POST;
         var loader:URLLoader = new URLLoader();
         packet.loader = loader;
         loader.addEventListener(Event.COMPLETE, this.commandSentHandler);
         loader.addEventListener(IOErrorEvent.IO_ERROR, this.ioErrorHandlerCommands);
         loader.addEventListener(SecurityErrorEvent.SECURITY_ERROR, this.ioErrorHandlerCommands);
         loader.addEventListener(HTTPStatusEvent.HTTP_STATUS, this.onPacketStatus);
         this.packetTimeout = new Timer(20000, 1);
         this.packetTimeout.addEventListener(TimerEvent.TIMER, this.onPacketTimeout);
         this.packetTimeout.start();
         try { loader.load(urlRequest); }
         catch(error:Error) { this.processCommandsTimeout(); }
      }

      private function onPacketStatus(event:HTTPStatusEvent):void
      {
         if(this.currentPacket != null && this.currentPacket.loader === event.currentTarget && event.status > 0)
            this.packetStatus = event.status;
      }

      private function onPacketTimeout(event:TimerEvent):void
      {
         this.processCommandsTimeout();
      }

      private function releasePacketLoader(cancel:Boolean):void
      {
         if(this.packetTimeout != null) {
            this.packetTimeout.stop();
            this.packetTimeout.removeEventListener(TimerEvent.TIMER, this.onPacketTimeout);
            this.packetTimeout = null;
         }
         if(this.currentPacket == null || this.currentPacket.loader == null) return;
         var loader:URLLoader = this.currentPacket.loader;
         loader.removeEventListener(Event.COMPLETE, this.commandSentHandler);
         loader.removeEventListener(IOErrorEvent.IO_ERROR, this.ioErrorHandlerCommands);
         loader.removeEventListener(SecurityErrorEvent.SECURITY_ERROR, this.ioErrorHandlerCommands);
         loader.removeEventListener(HTTPStatusEvent.HTTP_STATUS, this.onPacketStatus);
         if(cancel) {
            try { loader.close(); }
            catch(error:Error) { }
         }
         this.currentPacket.loader = null;
      }

      public function tryCallback():void
      {
         if(this.callbackFunctionServer == null) return;
         var callback:Function = this.callbackFunctionServer;
         this.callbackFunctionServer = null;
         try { callback.apply(); }
         catch(error:Error) { this.notifyConnection("blocked", "invalid_game_state"); }
      }

      public function commandSentHandler(event:Event):void
      {
         if(this.currentPacket == null || this.currentPacket.loader !== event.currentTarget) return;
         if(this.packetStatus >= 400) {
            this.processCommandsTimeout();
            return;
         }
         var result:Object = null;
         try { result = com.adobe.serialization.json.JSON.decode(String(this.currentPacket.loader.data)); }
         catch(error:Error) {
            this.processCommandsTimeout();
            return;
         }
         if(result != null && result.result == "success") {
            this.releasePacketLoader(false);
            this.previousPacketFailed = false;
            this.currentPacketFailed = false;
            this.currentPacket = null;
            this.notifyConnection("saved");
            if(this.commands.length) this.sendCommands();
            else this.tryCallback();
         } else if(result != null && result.result == "error") {
            this.showErrorSync(result.error ? String(result.error) : ERROR_SYNC);
         } else {
            this.processCommandsTimeout();
         }
      }

      public function processCommandsTimeout():void
      {
         if(this.halted || this.currentPacket == null || this.packetRetry != null) return;
         this.releasePacketLoader(true);
         if(isPermanentStatus(this.packetStatus)) {
            this.showErrorSync("http_" + this.packetStatus);
            return;
         }
         this.currentPacketFailed = true;
         this.notifyConnection("retry");
         this.packetRetry = new Timer(retryDelay(this.currentPacket.tries), 1);
         this.packetRetry.addEventListener(TimerEvent.TIMER, this.onPacketRetry);
         this.packetRetry.start();
      }

      private function onPacketRetry(event:TimerEvent):void
      {
         this.packetRetry.removeEventListener(TimerEvent.TIMER, this.onPacketRetry);
         this.packetRetry = null;
         this.sendPacket(this.currentPacket);
      }

      public function ioErrorHandlerCommands(event:* = null):*
      {
         if(this.currentPacket != null && (event == null || this.currentPacket.loader === event.currentTarget))
            this.processCommandsTimeout();
      }

      public function showErrorSync(code:String, detail:String = "", data:Object = null, fatal:Boolean = false):void
      {
         this.halted = true;
         this.releasePacketLoader(true);
         if(this.packetRetry != null) {
            this.packetRetry.stop();
            this.packetRetry.removeEventListener(TimerEvent.TIMER, this.onPacketRetry);
            this.packetRetry = null;
         }
         this.notifyConnection("blocked", code);
      }

      public function onTrackIoError(event:IOErrorEvent):void { }

