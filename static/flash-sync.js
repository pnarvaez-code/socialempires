(function () {
    'use strict';
    var status = document.getElementById('flash-save-status');
    window.flashSaveState = function (state, code) {
        if (state === 'retry') {
            status.textContent = 'Reconectando. Las acciones pendientes se guardarán cuando vuelva la conexión.';
            status.hidden = false;
        } else if (state === 'blocked') {
            status.textContent = code === 'http_401' || code === 'http_403' || code === 'http_409'
                ? 'La sesión o la partida cambió. Reabre el juego para continuar. Hay acciones sin confirmar.'
                : 'El servidor rechazó la solicitud. Hay acciones sin confirmar.';
            status.hidden = false;
        } else if (state === 'saved') {
            status.textContent = 'Partida guardada.';
            status.hidden = false;
        } else if (state === 'connected') {
            status.hidden = true;
        }
    };
}());
