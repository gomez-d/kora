
(function () {
  "use strict";

  function ensureChatPanel() {
    if (document.getElementById("kora-chat-panel")) return;

    var panel = document.createElement("div");
    panel.id = "kora-chat-panel";
    panel.className = "kora-chat-panel";
    panel.setAttribute("aria-hidden", "true");

    panel.innerHTML = `
      <div class="kora-chat-panel__header">
        <div class="kora-chat-panel__brand">
          <span class="kora-chat-panel__logo" aria-hidden="true">
            <svg viewBox="0 0 40 40" width="28" height="28">
              <circle cx="20" cy="20" r="18"
                fill="none" stroke="#c62828" stroke-width="2.5"/>
              <path d="M20 28c-5.2-4.4-8.5-7.2-8.5-10.6
                0-2.4 1.8-4.2 4.2-4.2
                1.4 0 2.7.7 3.5 1.8
                .8-1.1 2.1-1.8 3.5-1.8
                2.4 0 4.2 1.8 4.2 4.2
                0 3.4-3.3 6.2-8.5 10.6z"
                fill="#c62828"/>
            </svg>
          </span>
          <span class="kora-chat-panel__title">KORA CHAT</span>
        </div>

        <button type="button" id="kora-chat-close"
          class="kora-chat-panel__close" aria-label="Cerrar chat">
          <svg width="18" height="18" viewBox="0 0 24 24"
            fill="none" stroke="currentColor" stroke-width="2.2"
            stroke-linecap="round">
            <path d="M6 6l12 12M18 6L6 18"/>
          </svg>
        </button>
      </div>

      <div class="kora-chat-panel__messages" id="kora-chat-messages">
        <div class="kora-chat-msg kora-chat-msg--bot">
          <p>¡Hola! Soy Kora. ¿En qué puedo ayudarte con tu alimentación?</p>
        </div>
      </div>

      <form class="kora-chat-panel__form" id="kora-chat-form">
        <input type="text" id="kora-chat-input"
          class="kora-chat-panel__input" placeholder="Aa"
          autocomplete="off" required/>

        <button type="submit" id="kora-chat-send"
          class="kora-chat-panel__send" aria-label="Enviar">
          <svg width="18" height="18" viewBox="0 0 24 24"
            fill="none" stroke="#fff" stroke-width="2.4"
            stroke-linecap="round" stroke-linejoin="round">
            <path d="M5 12h14M13 6l6 6-6 6"/>
          </svg>
        </button>
      </form>
    `;

    document.body.appendChild(panel);
  }

  function injectStyles() {
    if (document.getElementById("kora-chat-styles")) return;

    var style = document.createElement("style");
    style.id = "kora-chat-styles";

    style.textContent = `
      .kora-chat-panel {
        position: fixed;
        bottom: 90px;
        right: 24px;
        width: 340px;
        max-width: calc(100vw - 28px);
        height: 520px;
        max-height: calc(100vh - 110px);
        background: #f5f5f7;
        border-radius: 22px;
        box-shadow: 0 16px 48px rgba(0,0,0,.16),
                    0 2px 8px rgba(0,0,0,.06);
        display: flex;
        flex-direction: column;
        z-index: 9999;
        opacity: 0;
        transform: translateY(18px) scale(.97);
        pointer-events: none;
        transition: opacity .22s ease, transform .22s ease;
        overflow: hidden;
        font-family:"Cormorant SC", Serif, Serif; 'Segoe UI', system-ui, sans-serif;
        color: #1a1a1a;
      }

      .kora-chat-panel.is-open {
        opacity: 1;
        transform: none;
        pointer-events: auto;
      }

      .kora-chat-panel__header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 14px 16px 12px;
        background: #fff;
        border-bottom: 1px solid rgba(0,0,0,.06);
      }

      .kora-chat-panel__brand {
        display: flex;
        align-items: center;
        gap: 10px;
      }

      .kora-chat-panel__logo {
        display: flex;
        align-items: center;
        justify-content: center;
        line-height: 0;
      }

      .kora-chat-panel__title {
        font-size: 1.2rem;
        font-weight: 700;
        letter-spacing: .04em;
        color: #c62828;
        text-transform: uppercase;
      }

      .kora-chat-panel__close {
        background: transparent;
        border: none;
        color: #9e9e9e;
        cursor: pointer;
        padding: 6px;
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
      }

      .kora-chat-panel__close:hover {
        background: rgba(0,0,0,.05);
        color: #424242;
      }

      .kora-chat-panel__messages {
        flex: 1;
        overflow-y: auto;
        padding: 16px 14px;
        display: flex;
        flex-direction: column;
        gap: 12px;
        background: #f0f0f2;
        scrollbar-width: thin;
      }

      .kora-chat-panel__messages::-webkit-scrollbar {
        width: 6px;
      }

      .kora-chat-panel__messages::-webkit-scrollbar-thumb {
        background: rgba(0,0,0,.15);
        border-radius: 3px;
      }

      .kora-chat-msg {
        max-width: 82%;
        padding: 11px 14px;
        border-radius: 18px;
        font-size: .9rem;
        line-height: 1.45;
        overflow-wrap: break-word;
      }

      .kora-chat-msg--user {
        align-self: flex-end;
        background: #c62828;
        color: #fff;
        border-bottom-right-radius: 6px;
        box-shadow: 0 2px 6px rgba(198,40,40,.25);
      }

      .kora-chat-msg--bot {
        align-self: flex-start;
        background: #e8e8ea;
        color: #222;
        border-bottom-left-radius: 6px;
      }

      .kora-chat-msg--loading {
        align-self: flex-start;
        background: #e8e8ea;
        color: #757575;
        font-style: italic;
      }

      .kora-chat-msg--error {
        align-self: flex-start;
        background: #fdecea;
        color: #b71c1c;
      }

      .kora-chat-msg p {
        margin: 0;
      }

      .kora-chat-panel__form {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 12px 14px 14px;
        background: #fff;
        border-top: 1px solid rgba(0,0,0,.06);
      }

      .kora-chat-panel__input {
        flex: 1;
        min-width: 0;
        border: none;
        background: #f0f0f2;
        border-radius: 22px;
        padding: 12px 16px;
        font-size: .95rem;
        outline: none;
        color: #1a1a1a;
      }

      .kora-chat-panel__input::placeholder {
        color: #9e9e9e;
        font-weight: 500;
      }

      .kora-chat-panel__input:focus {
        box-shadow: 0 0 0 2px rgba(198,40,40,.25);
      }

      .kora-chat-panel__send {
        width: 42px;
        height: 42px;
        flex-shrink: 0;
        border: none;
        border-radius: 50%;
        background: #c62828;
        color: #fff;
        cursor: pointer;
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 3px 10px rgba(198,40,40,.35);
        transition: transform .12s, background .15s;
      }

      .kora-chat-panel__send:hover {
        background: #b71c1c;
        transform: scale(1.04);
      }

      .kora-chat-panel__send:disabled {
        opacity: .5;
        cursor: not-allowed;
        transform: none;
      }

      .kora-chat-toggle {
        position: fixed;
        bottom: 24px;
        right: 24px;
        width: 56px;
        height: 56px;
        border-radius: 50%;
        border: none;
        background: #c62828;
        color: #fff;
        font-size: 1.4rem;
        box-shadow: 0 6px 20px rgba(198,40,40,.4);
        cursor: pointer;
        z-index: 9998;
      }
    `;

    document.head.appendChild(style);
  }

  function openPanel() {
    var panel = document.getElementById("kora-chat-panel");
    if (!panel) return;

    panel.classList.add("is-open");
    panel.setAttribute("aria-hidden", "false");
  }

  function closePanel() {
    var panel = document.getElementById("kora-chat-panel");
    if (!panel) return;

    panel.classList.remove("is-open");
    panel.setAttribute("aria-hidden", "true");
  }

  function appendMessage(text, type) {
    var messagesBox = document.getElementById("kora-chat-messages");
    if (!messagesBox) return null;

    var div = document.createElement("div");
    div.className = "kora-chat-msg kora-chat-msg--" + type;

    var p = document.createElement("p");
    p.textContent = text;

    div.appendChild(p);
    messagesBox.appendChild(div);
    messagesBox.scrollTop = messagesBox.scrollHeight;

    return div;
  }

  function setSending(isSending) {
    var sendBtn = document.getElementById("kora-chat-send");
    var input = document.getElementById("kora-chat-input");

    if (sendBtn) sendBtn.disabled = isSending;
    if (input) input.disabled = isSending;
  }

  function init() {
    ensureChatPanel();
    injectStyles();

    var toggleBtn = document.getElementById("kora-chat-toggle");

    if (!toggleBtn) {
      toggleBtn = document.createElement("button");
      toggleBtn.id = "kora-chat-toggle";
      toggleBtn.className = "kora-chat-toggle";
      toggleBtn.type = "button";
      toggleBtn.setAttribute("aria-label", "Abrir chat Kora AI");
      toggleBtn.textContent = "💬";
      document.body.appendChild(toggleBtn);
    }

    toggleBtn.addEventListener("click", function () {
      var panel = document.getElementById("kora-chat-panel");

      if (panel && panel.classList.contains("is-open")) {
        closePanel();
      } else {
        openPanel();
      }
    });

    var closeBtn = document.getElementById("kora-chat-close");
    if (closeBtn) closeBtn.addEventListener("click", closePanel);
  }

  window.KoraChatUI = {
    init: init,
    open: openPanel,
    close: closePanel,
    appendMessage: appendMessage,
    setSending: setSending
  };

  init();
})();
