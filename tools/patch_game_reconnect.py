"""Insert reconnect methods into the original SWF's exported CommandManager."""

import hashlib
import sys
from pathlib import Path


root = Path(__file__).resolve().parents[1]
original_hash = '072a486392cdb420ed60ea78a3dd785f55f8d61fea12719a653d2b678fe3251b'
source = root / 'assets/flash/SocialEmpires0926bsec.swf'
if hashlib.sha256(source.read_bytes()).hexdigest() != original_hash:
    raise SystemExit('Unexpected base SWF. Verify the CommandManager before rebuilding.')

exported_class = Path(sys.argv[1])
original = exported_class.read_text()
imports = '   import flash.events.*;'
if original.count(imports) != 1:
    raise SystemExit('Expected CommandManager imports were not found.')
original = original.replace(imports, imports + '\n   import flash.external.ExternalInterface;')
begin = original.index('      public function getInfo(')
end = original.index('      public function getURLWithUserID(', begin)
reconnect = (root / 'client/reconnect/command_methods.as').read_text()
patched = original[:begin] + reconnect + '\n' + original[end:]

begin = patched.index('      private function reloadOnSyncError(')
end = patched.index('      public function reloadOnEndQuest(', begin)
exported_class.write_text(patched[:begin] + patched[end:])
