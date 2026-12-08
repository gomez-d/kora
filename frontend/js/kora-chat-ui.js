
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
          <span class="kora-chat-panel__logo">
              <img src="../images/cora.svg" alt="Kora" />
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
    class="kora-chat-panel__send"
    aria-label="Enviar">

          <svg
              xmlns="http://www.w3.org/2000/svg"
              width="22"
              height="22"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2.5"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true">

              <path d="M5 12h14"></path>
              <path d="m13 6 6 6-6 6"></path>
          </svg>

      </button>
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
        box-sizing: border-box;
        position: fixed;
        bottom: 90px;
        right: 24px;

        width: 520px;
        height: 700px;

        min-width: 340px;
        min-height: 420px;

        max-width: calc(100vw - 32px);
        max-height: calc(100vh - 110px);

        resize: both;
        overflow: hidden;

        background: #ffffff;
        border-radius: 24px;

        box-shadow:
          0 16px 48px rgba(0,0,0,.16),
          0 2px 8px rgba(0,0,0,.06);

        display: flex;
        flex-direction: column;

        z-index: 9999;

        opacity: 0;
        transform: translateY(18px) scale(.97);
        pointer-events: none;

        transition:
          opacity .22s ease,
          transform .22s ease;

        font-family: 'Segoe UI', Arial, sans-serif;
        color: #222;
      }
      .kora-chat-panel,
      .kora-chat-panel * {
          box-sizing: border-box;
      }

      .kora-chat-panel.is-open {
        opacity: 1;
        transform: none;
        pointer-events: auto;
      }

      /* HEADER */

      .kora-chat-panel__header {
        display: flex;
        align-items: center;
        justify-content: space-between;

        flex-shrink: 0;

        padding: 18px 22px;

        background: #ffffff;
        border-bottom: 1px solid #eeeeee;
      }

      .kora-chat-panel__brand {
        display: flex;
        align-items: center;
        gap: 12px;
      }

      .kora-chat-panel__logo {
        display: flex;
        align-items: center;
        justify-content: center;
        line-height: 0;
      }

      .kora-chat-panel__title {
        font-size: 25px;
        font-weight: 700;
        letter-spacing: .05em;
        color: #aa112e;
        transform: translateY(-55%);
        font-family:"Newsreader", Serif ;
      }

      .kora-chat-panel__close {
        background: transparent;
        border: none;
        color: #888;
        cursor: pointer;
        padding: 8px;
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
      }

      .kora-chat-panel__close:hover {
        background: #f3f3f3;
        color: #333;
      }

      /* MENSAJES */

      .kora-chat-panel__messages {
        flex: 1;
        min-height: 0;

        overflow-y: auto;
        overflow-x: hidden;

        padding: 24px 20px;

        display: flex;
        flex-direction: column;
        gap: 18px;

        background: #f7f7f8;

        scrollbar-width: thin;
        scrollbar-color: #cccccc transparent;
      }

      .kora-chat-panel__messages::-webkit-scrollbar {
        width: 7px;
      }

      .kora-chat-panel__messages::-webkit-scrollbar-thumb {
        background: #cccccc;
        border-radius: 10px;
      }

      .kora-chat-msg {
        max-width: 92%;
        width: fit-content;

        padding: 16px 19px;

        border-radius: 18px;

        font-family: 'Segoe UI', Arial, sans-serif;
        font-size: 15px;
        line-height: 1.65;

        overflow-wrap: anywhere;
        word-break: normal;
      }

      /* MENSAJES DEL USUARIO */

      .kora-chat-msg--user {
        align-self: flex-end;

        background: #aa112e;
        color: #ffffff;

        border-bottom-right-radius: 5px;

        box-shadow: 0 2px 6px rgba(198,40,40,.15);
      }

      /* RESPUESTAS DE KORA */

      .kora-chat-msg--bot {
        align-self: flex-start;

        background: #ffffff;
        color: #292929;

        border: 1px solid #eeeeee;
        border-bottom-left-radius: 5px;

        box-shadow: 0 2px 8px rgba(0,0,0,.035);
      }

      /* FORMATO DEL CONTENIDO DEL LLM */

      .kora-chat-msg--bot p {
        margin: 0 0 12px;
      }

      .kora-chat-msg--bot p:last-child {
        margin-bottom: 0;
      }

      .kora-chat-msg--bot strong {
        font-weight: 700;
        color: #222;
      }

      .kora-chat-msg--bot ul,
      .kora-chat-msg--bot ol {
        padding-left: 23px;
        margin: 10px 0 14px;
      }

      .kora-chat-msg--bot li {
        margin-bottom: 7px;
        padding-left: 3px;
      }

      .kora-chat-msg--bot h3 {
        font-size: 16px;
        margin: 15px 0 8px;
        color: #a91f1f;
      }

      .kora-chat-msg--bot code {
        background: #f1f1f1;
        padding: 2px 5px;
        border-radius: 4px;
        font-size: .9em;
      }

      .kora-chat-msg--loading {
        align-self: flex-start;
        background: #eeeeef;
        color: #777;
        font-style: italic;
      }

      .kora-chat-msg--error {
        align-self: flex-start;
        background: #fdecea;
        color: #b71c1c;
      }

      /* FORMULARIO */

      .kora-chat-panel__form {
        display: flex;
        align-items: center;
        gap: 12px;

        flex-shrink: 0;

        padding: 18px 20px 20px;

        background: #ffffff;
        border-top: 1px solid #eeeeee;
      }

      .kora-chat-panel__input {
        flex: 1;
        min-width: 0;

        border: 1px solid #e5e5e5;
        background: #f7f7f8;

        border-radius: 24px;

        padding: 15px 19px;

        font-family: 'Segoe UI', Arial, sans-serif;
        font-size: 15px;

        outline: none;
        color: #222;
      }

      .kora-chat-panel__input::placeholder {
        color: #999;
      }

      .kora-chat-panel__input:focus {
        border-color: #aa112e;
        box-shadow: 0 0 0 2px rgba(198,40,40,.10);
      }

      .kora-chat-panel__send {
        width: 48px;
        height: 48px;
        flex-shrink: 0;

        border: none;
        border-radius: 50%;

        background: #aa112e;
        color: #fff;

        cursor: pointer;

        display: flex;
        align-items: center;
        justify-content: center;

        box-shadow: 0 3px 10px rgba(198,40,40,.25);

        transition: transform .15s, background .15s;
      }

      .kora-chat-panel__send:hover {
        background: #a91f1f;
        transform: scale(1.05);
      }

      .kora-chat-panel__send:disabled {
        opacity: .5;
        cursor: not-allowed;
        transform: none;
      }

      /* BOTÓN FLOTANTE ÚNICO */

      .kora-chat-toggle {
        position: fixed;
        bottom: 24px;
        right: 24px;

        width: 60px;
        height: 60px;

        border-radius: 50%;
        border: none;

        background: #aa112e;
        color: #fff;

        cursor: pointer;

        box-shadow: 0 6px 20px rgba(198,40,40,.3);

        z-index: 9998;
      }

      /* PANTALLAS PEQUEÑAS */

      @media (max-width: 600px) {
        .kora-chat-panel {
          right: 10px;
          bottom: 85px;

          width: calc(100vw - 20px);
          height: min(680px, calc(100vh - 105px));

          min-width: 0;
          min-height: 350px;

          max-width: calc(100vw - 20px);
          max-height: calc(100vh - 95px);

          resize: none;
          border-radius: 20px;
        }

        .kora-chat-panel__messages {
          padding: 17px 13px;
        }

        .kora-chat-msg {
          max-width: 96%;
          font-size: 14px;
        }
      }
            .kora-chat-panel__send {
        width: 48px;
        height: 48px;
        min-width: 48px;
        flex-shrink: 0;

        border: none;
        border-radius: 50%;

        background: #aa112e;
        color: #ffffff;

        cursor: pointer;

        display: flex;
        align-items: center;
        justify-content: center;

        padding: 0;

        box-shadow: 0 3px 10px rgba(198,40,40,.25);
    }

    .kora-chat-panel__send svg {
        display: block;
        width: 22px;
        height: 22px;
        stroke: #ffffff;
        flex-shrink: 0;
    }
    .kora-chat-panel__logo {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 42px;
    height: 42px;
    flex-shrink: 0;
}

.kora-chat-panel__logo img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: contain;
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

  
function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, function (char) {
        return {
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        }[char];
    });
}

function formatBotMessage(value) {
    var lines = escapeHTML(value)
        .replace(/\r/g, "")
        .split("\n");

    var html = [];
    var paragraph = [];
    var listType = null;

    function inlineFormat(text) {
        return text
            .replace(/`([^`]+)`/g, "<code>$1</code>")
            .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
            .replace(/\*(.*?)\*/g, "<em>$1</em>");
    }

    function flushParagraph() {
        if (paragraph.length) {
            html.push("<p>" + inlineFormat(paragraph.join(" ")) + "</p>");
            paragraph = [];
        }
    }

    function closeList() {
        if (listType) {
            html.push("</" + listType + ">");
            listType = null;
        }
    }

    lines.forEach(function (line) {
        var trimmed = line.trim();

        if (!trimmed) {
            flushParagraph();
            closeList();
            return;
        }

        var heading = trimmed.match(/^#{1,3}\s+(.+)$/);

        if (heading) {
            flushParagraph();
            closeList();
            html.push("<h3>" + inlineFormat(heading[1]) + "</h3>");
            return;
        }

        var bullet = trimmed.match(/^[-*•]\s+(.+)$/);
        var numbered = trimmed.match(/^\d+[.)]\s+(.+)$/);

        if (bullet || numbered) {
            flushParagraph();

            var newType = bullet ? "ul" : "ol";

            if (listType !== newType) {
                closeList();
                html.push("<" + newType + ">");
                listType = newType;
            }

            html.push("<li>" + inlineFormat(
                bullet ? bullet[1] : numbered[1]
            ) + "</li>");

            return;
        }

        closeList();
        paragraph.push(trimmed);
    });

    flushParagraph();
    closeList();

    return html.join("");
}

function appendMessage(text, type) {
    var messagesBox = document.getElementById("kora-chat-messages");

    if (!messagesBox) return null;

    var div = document.createElement("div");
    div.className = "kora-chat-msg kora-chat-msg--" + type;

    if (type === "bot") {
        div.innerHTML = formatBotMessage(text);
    } else {
        var p = document.createElement("p");
        p.textContent = text;
        div.appendChild(p);
    }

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

    // Crear un botón únicamente si la página no tiene uno.
    if (!toggleBtn) {
        toggleBtn = document.createElement("button");
        toggleBtn.id = "kora-chat-toggle";
        toggleBtn.className = "kora-chat-toggle";
        toggleBtn.type = "button";
        toggleBtn.setAttribute("aria-label", "Abrir chat Kora AI");
        toggleBtn.textContent = "💬";

        document.body.appendChild(toggleBtn);
    }

    // Evitar registrar eventos duplicados.
    if (!toggleBtn.dataset.koraBound) {
        toggleBtn.dataset.koraBound = "true";

        toggleBtn.addEventListener("click", function () {
            var panel = document.getElementById("kora-chat-panel");

            if (panel && panel.classList.contains("is-open")) {
                closePanel();
            } else {
                openPanel();
            }
        });
    }

    var closeBtn = document.getElementById("kora-chat-close");

    if (closeBtn && !closeBtn.dataset.koraBound) {
        closeBtn.dataset.koraBound = "true";
        closeBtn.addEventListener("click", closePanel);
    }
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
