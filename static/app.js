/* ------------------------------------------------------------------ */
/*  Voice data keyed by model version                                 */
/* ------------------------------------------------------------------ */
const VOICES = {
  "2.2.0.0": [
    { id: "saturn_zh_female_keainvsheng_tob",    name: "可爱女声" },
    { id: "saturn_zh_female_wenrouwenya_tob",    name: "温柔文雅" },
    { id: "saturn_zh_female_chengshujiejie_tob", name: "成熟姐姐" },
    { id: "saturn_zh_female_aojiaonvyou_tob",    name: "傲娇女友" },
    { id: "saturn_zh_female_tiexinnvyou_tob",    name: "贴心女友" },
    { id: "saturn_zh_female_nuanxinxuejie_tob",  name: "暖心学姐" },
    { id: "saturn_zh_female_bingjiaojiejie_tob", name: "病娇姐姐" },
    { id: "saturn_zh_female_wumeiyujie_tob",     name: "妩媚御姐" },
    { id: "saturn_zh_female_xingganyujie_tob",   name: "性感御姐" },
    { id: "saturn_zh_male_aojiaogongzi_tob",     name: "傲娇公子" },
    { id: "saturn_zh_male_chengshuzongcai_tob",  name: "成熟总裁" },
    { id: "saturn_zh_male_cixingnansang_tob",    name: "磁性男嗓" },
    { id: "saturn_zh_male_badaoshaoye_tob",      name: "霸道少爷" },
    { id: "saturn_zh_male_fengfashaonian_tob",   name: "风发少年" },
    { id: "saturn_zh_male_bujiqingnian_tob",     name: "不羁青年" },
    { id: "saturn_zh_male_fuheigongzi_tob",      name: "腹黑公子" },
    { id: "saturn_zh_male_aomanshaoye_tob",      name: "傲慢少爷" },
    { id: "saturn_zh_male_aojiaojingying_tob",   name: "傲娇精英" },
    { id: "saturn_zh_male_aiqilingren_tob",      name: "爱情猎人" },
    { id: "saturn_zh_male_bingjiaobailian_tob",  name: "病娇白莲" },
    { id: "saturn_zh_male_cujingnanyou_tob",     name: "粗犷男友" },
  ],
  SC: [
    { id: "ICL_zh_female_keainvsheng_tob",    name: "可爱女声" },
    { id: "ICL_zh_female_wenrouwenya_tob",    name: "温柔文雅" },
    { id: "ICL_zh_female_chengshujiejie_tob", name: "成熟姐姐" },
    { id: "ICL_zh_female_aojiaonvyou_tob",    name: "傲娇女友" },
    { id: "ICL_zh_female_tiexinnvyou_tob",    name: "贴心女友" },
    { id: "ICL_zh_female_nuanxinxuejie_tob",  name: "暖心学姐" },
    { id: "ICL_zh_female_bingjiaojiejie_tob", name: "病娇姐姐" },
    { id: "ICL_zh_female_wumeiyujie_tob",     name: "妩媚御姐" },
    { id: "ICL_zh_female_xingganyujie_tob",   name: "性感御姐" },
    { id: "ICL_zh_male_aojiaogongzi_tob",     name: "傲娇公子" },
    { id: "ICL_zh_male_chengshuzongcai_tob",  name: "成熟总裁" },
    { id: "ICL_zh_male_cixingnansang_tob",    name: "磁性男嗓" },
    { id: "ICL_zh_male_badaoshaoye_tob",      name: "霸道少爷" },
    { id: "ICL_zh_male_fengfashaonian_tob",   name: "风发少年" },
    { id: "ICL_zh_male_bujiqingnian_tob",     name: "不羁青年" },
    { id: "ICL_zh_male_fuheigongzi_tob",      name: "腹黑公子" },
    { id: "ICL_zh_male_aomanshaoye_tob",      name: "傲慢少爷" },
    { id: "ICL_zh_male_aojiaojingying_tob",   name: "傲娇精英" },
    { id: "ICL_zh_male_aiqilingren_tob",      name: "爱情猎人" },
    { id: "ICL_zh_male_bingjiaobailian_tob",  name: "病娇白莲" },
    { id: "ICL_zh_male_cujingnanyou_tob",     name: "粗犷男友" },
  ],
  "1.2.1.1": [
    { id: "zh_female_vv_jupiter_bigtts",      name: "vv 活泼女声" },
    { id: "zh_female_xiaohe_jupiter_bigtts",  name: "小禾 甜美女声" },
    { id: "zh_male_yunzhou_jupiter_bigtts",   name: "云舟 沉稳男声" },
    { id: "zh_male_xiaotian_jupiter_bigtts",  name: "小天 磁性男声" },
  ],
  O: [
    { id: "zh_female_vv_jupiter_bigtts",      name: "vv 活泼女声" },
    { id: "zh_female_xiaohe_jupiter_bigtts",  name: "小禾 甜美女声" },
    { id: "zh_male_yunzhou_jupiter_bigtts",   name: "云舟 沉稳男声" },
    { id: "zh_male_xiaotian_jupiter_bigtts",  name: "小天 磁性男声" },
  ],
};

/* ------------------------------------------------------------------ */
/*  PCM audio player – plays Int16LE / 24 kHz chunks in sequence      */
/* ------------------------------------------------------------------ */
class PCMPlayer {
  constructor() {
    this.ctx = null;
    this.gain = null;
    this.nextTime = 0;
    this.sources = [];
  }

  _ensureCtx() {
    if (this.ctx) return;
    this.ctx = new AudioContext();
    this.gain = this.ctx.createGain();
    this.gain.connect(this.ctx.destination);
  }

  feed(pcmBuf) {
    this._ensureCtx();
    const int16 = new Int16Array(pcmBuf);
    if (int16.length === 0) return;

    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;

    const ab = this.ctx.createBuffer(1, float32.length, 24000);
    ab.getChannelData(0).set(float32);

    const src = this.ctx.createBufferSource();
    src.buffer = ab;
    src.connect(this.gain);

    const t = Math.max(this.ctx.currentTime + 0.02, this.nextTime);
    src.start(t);
    this.nextTime = t + ab.duration;

    src.onended = () => {
      const idx = this.sources.indexOf(src);
      if (idx !== -1) this.sources.splice(idx, 1);
    };
    this.sources.push(src);
  }

  stop() {
    for (const s of this.sources) {
      try { s.stop(); } catch (_) { /* already ended */ }
    }
    this.sources = [];
    this.nextTime = 0;
  }

  resume() {
    if (this.ctx && this.ctx.state === "suspended") this.ctx.resume();
  }
}

/* ------------------------------------------------------------------ */
/*  Main application                                                  */
/* ------------------------------------------------------------------ */
class VoiceChat {
  constructor() {
    this.ws = null;
    this.audioContext = null;   // mic capture context
    this.workletNode = null;
    this.mediaStream = null;
    this.player = new PCMPlayer();

    this.mode = "full_duplex";
    this.isConnected = false;
    this.isSessionActive = false;
    this.isMicActive = false;
    this.isPttPressed = false;

    this._userBubble = null;
    this._botBubble = null;

    this._bindUI();
  }

  /* ---------- UI binding ---------- */

  _bindUI() {
    this.$status      = document.getElementById("status");
    this.$statusDot   = document.getElementById("status-dot");
    this.$chatArea    = document.getElementById("chat-area");
    this.$connectBtn  = document.getElementById("btn-connect");
    this.$micBtn      = document.getElementById("btn-mic");
    this.$pttBtn      = document.getElementById("btn-ptt");
    this.$modelSelect = document.getElementById("model-select");
    this.$modeSelect  = document.getElementById("mode-select");
    this.$voiceSelect = document.getElementById("voice-select");
    this.$systemPrompt      = document.getElementById("system-prompt");
    this.$systemPromptLabel = document.getElementById("system-prompt-label");
    this.$systemPromptHint  = document.getElementById("system-prompt-hint");
    this.$botName       = document.getElementById("bot-name");
    this.$speakingStyle = document.getElementById("speaking-style");
    this.$enableMusic   = document.getElementById("enable-music");
    this.$speechRate    = document.getElementById("speech-rate");
    this.$speechRateVal = document.getElementById("speech-rate-val");
    this.$loudnessRate    = document.getElementById("loudness-rate");
    this.$loudnessRateVal = document.getElementById("loudness-rate-val");
    this.$textInput   = document.getElementById("text-input");
    this.$sendBtn     = document.getElementById("btn-send");
    this.$volumeBar   = document.getElementById("volume-bar");

    this._populateVoices();
    this._applyModelCapabilities();

    this.$connectBtn.onclick   = () => this._toggleConnection();
    this.$micBtn.onclick       = () => this._toggleMic();
    this.$sendBtn.onclick      = () => this._sendText();
    this.$modeSelect.onchange  = () => this._onModeChange();
    this.$modelSelect.onchange = () => {
      this._populateVoices();
      this._applyModelCapabilities();
    };
    this.$speechRate.oninput   = () => { this.$speechRateVal.textContent = this.$speechRate.value; };
    this.$loudnessRate.oninput = () => { this.$loudnessRateVal.textContent = this.$loudnessRate.value; };
    this.$textInput.onkeydown  = (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); this._sendText(); }
    };

    this.$pttBtn.onmousedown  = () => this._pttDown();
    this.$pttBtn.onmouseup    = () => this._pttUp();
    this.$pttBtn.onmouseleave = () => { if (this.isPttPressed) this._pttUp(); };
    this.$pttBtn.ontouchstart = (e) => { e.preventDefault(); this._pttDown(); };
    this.$pttBtn.ontouchend   = (e) => { e.preventDefault(); this._pttUp(); };

    this._refreshUI();
  }

  _populateVoices() {
    const model = this.$modelSelect.value;
    const voices = VOICES[model] || [];
    this.$voiceSelect.innerHTML = "";
    voices.forEach((v) => {
      const o = document.createElement("option");
      o.value = v.id;
      o.textContent = v.name;
      this.$voiceSelect.appendChild(o);
    });
  }

  /* Show/hide controls based on selected model's capability matrix. */
  _applyModelCapabilities() {
    const model = this.$modelSelect.value;
    const isSC  = model === "SC" || model === "2.2.0.0";
    const isO2  = model === "1.2.1.1";
    const isTwoOh = model === "2.2.0.0" || model === "1.2.1.1";

    if (isSC) {
      this.$systemPromptLabel.textContent = "角色描述 (character_manifest)";
      this.$systemPromptHint.textContent  = "SC 系列使用 character_manifest 描述角色；用官方克隆音色时可留空。";
    } else {
      this.$systemPromptLabel.textContent = "System Role (system_role)";
      this.$systemPromptHint.textContent  = "O 系列使用 system_role 描述人设背景；可配合 bot_name / speaking_style 微调。";
    }

    document.querySelectorAll(".o-series-only").forEach((el) => el.classList.toggle("hidden", isSC));
    document.querySelectorAll(".o2-only").forEach((el) => el.classList.toggle("hidden", !isO2));
    document.querySelectorAll(".two-oh-only").forEach((el) => el.classList.toggle("hidden", !isTwoOh));
  }

  _refreshUI() {
    const alive = this.isConnected && this.isSessionActive;
    this.$statusDot.className = "status-dot " + (alive ? "online" : "offline");
    this.$status.textContent = alive ? "会话中" : this.isConnected ? "已连接" : "未连接";
    this.$connectBtn.textContent = this.isConnected ? "断开" : "连接";
    this.$connectBtn.className = "btn " + (this.isConnected ? "btn-danger" : "btn-primary");

    const full = this.mode === "full_duplex";
    this.$micBtn.style.display = full ? "" : "none";
    this.$pttBtn.style.display = full ? "none" : "";
    this.$micBtn.className = "btn mic-btn" + (this.isMicActive ? " active" : "");
    this.$micBtn.innerHTML = this.isMicActive
      ? '<span class="rec-dot"></span> 录音中'
      : "🎤 开始录音";

    const canInteract = alive;
    this.$micBtn.disabled = !canInteract;
    this.$pttBtn.disabled = !canInteract;
    this.$sendBtn.disabled = !canInteract;
    this.$textInput.disabled = !canInteract;

    const settingsLocked = this.isConnected;
    this.$modelSelect.disabled    = settingsLocked;
    this.$modeSelect.disabled     = settingsLocked;
    this.$voiceSelect.disabled    = settingsLocked;
    this.$systemPrompt.disabled   = settingsLocked;
    this.$botName.disabled        = settingsLocked;
    this.$speakingStyle.disabled  = settingsLocked;
    this.$enableMusic.disabled    = settingsLocked;
    this.$speechRate.disabled     = settingsLocked;
    this.$loudnessRate.disabled   = settingsLocked;
  }

  /* ---------- Connection ---------- */

  _toggleConnection() {
    this.isConnected ? this._disconnect() : this._connect();
  }

  _connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    this.ws = new WebSocket(`${proto}//${location.host}/ws`);
    this.ws.binaryType = "arraybuffer";
    this.ws.onopen = () => {
      this.isConnected = true;
      this._addSystem("WebSocket 已连接，等待服务端就绪...");
      this._refreshUI();
    };
    this.ws.onmessage = (e) => this._onMessage(e);
    this.ws.onclose = () => {
      this.isConnected = false;
      this.isSessionActive = false;
      this._stopMic();
      this._addSystem("连接已关闭");
      this._refreshUI();
    };
    this.ws.onerror = () => this._addSystem("WebSocket 连接出错");
  }

  _disconnect() {
    this._stopMic();
    this.player.stop();
    if (this.ws) { this.ws.close(); this.ws = null; }
    this.isConnected = false;
    this.isSessionActive = false;
    this._refreshUI();
  }

  /* ---------- Session ---------- */

  _startSession() {
    if (!this.ws) return;
    const model = this.$modelSelect.value;
    const isTwoOh = model === "2.2.0.0" || model === "1.2.1.1";
    const config = {
      model,
      speaker: this.$voiceSelect.value,
      mode: this.mode,
      system_prompt: this.$systemPrompt.value.trim(),
      bot_name: this.$botName.value.trim(),
      speaking_style: this.$speakingStyle.value.trim(),
      enable_music: this.$enableMusic.checked,
    };
    if (isTwoOh) {
      config.speech_rate = parseInt(this.$speechRate.value, 10);
      config.loudness_rate = parseInt(this.$loudnessRate.value, 10);
    }
    this.ws.send(JSON.stringify({ type: "start_session", config }));
    this._addSystem("正在启动会话...");
  }

  /* ---------- WebSocket messages ---------- */

  _onMessage(e) {
    if (e.data instanceof ArrayBuffer) {
      this.player.feed(e.data);
      return;
    }
    try { this._handleJSON(JSON.parse(e.data)); }
    catch (err) { console.error("parse error", err); }
  }

  _handleJSON(msg) {
    switch (msg.type) {
      case "ready":
        this._addSystem("服务端就绪");
        this._startSession();
        break;

      case "session_started":
        this.isSessionActive = true;
        this._addSystem("会话已启动" + (msg.dialog_id ? `  (dialog ${msg.dialog_id.slice(0,8)}...)` : ""));
        this._refreshUI();
        if (this.mode === "full_duplex") this._startMic();
        break;

      case "session_finished":
        this.isSessionActive = false;
        this._addSystem("会话已结束");
        this._refreshUI();
        break;

      case "asr_info":
        this.player.stop();
        this._ensureUserBubble();
        break;

      case "asr_text":
        this._ensureUserBubble();
        this._updateUserBubble(msg.text, msg.is_interim);
        break;

      case "asr_ended":
        this._finalizeUserBubble();
        break;

      case "chat_text":
        this._appendBotText(msg.content);
        break;

      case "chat_ended":
        this._finalizeBotBubble();
        break;

      case "tts_start":
        break;

      case "tts_sentence_end":
      case "tts_ended":
        break;

      case "text_query_confirmed":
        break;

      case "usage":
        if (msg.usage) {
          const u = msg.usage;
          console.log("Token usage:", u);
        }
        break;

      case "error":
        this._addSystem("⚠ " + (msg.message || "未知错误"));
        break;

      default:
        console.log("unhandled:", msg);
    }
  }

  /* ---------- Microphone ---------- */

  async _startMic() {
    if (this.isMicActive) return;
    try {
      this.audioContext = new AudioContext();
      await this.audioContext.audioWorklet.addModule("/static/audio-processor.js");

      this.mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
      });

      const source = this.audioContext.createMediaStreamSource(this.mediaStream);
      this.workletNode = new AudioWorkletNode(this.audioContext, "audio-capture-processor", {
        processorOptions: { sampleRate: this.audioContext.sampleRate },
      });

      this.workletNode.port.onmessage = (ev) => {
        const d = ev.data;
        if (d.type === "audio") {
          if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            if (this.mode === "full_duplex" || this.isPttPressed) {
              this.ws.send(new Uint8Array(d.buffer));
            }
          }
        } else if (d.type === "volume") {
          this._setVolume(d.level);
        }
      };

      source.connect(this.workletNode);
      const mute = this.audioContext.createGain();
      mute.gain.value = 0;
      this.workletNode.connect(mute);
      mute.connect(this.audioContext.destination);

      this.isMicActive = true;
      this.player.resume();
      this._refreshUI();
    } catch (err) {
      this._addSystem("麦克风启动失败: " + err.message);
    }
  }

  _stopMic() {
    if (this.workletNode) { this.workletNode.disconnect(); this.workletNode = null; }
    if (this.mediaStream) { this.mediaStream.getTracks().forEach((t) => t.stop()); this.mediaStream = null; }
    if (this.audioContext) { this.audioContext.close().catch(() => {}); this.audioContext = null; }
    this.isMicActive = false;
    this._setVolume(0);
    this._refreshUI();
  }

  _toggleMic() { this.isMicActive ? this._stopMic() : this._startMic(); }

  _pttDown() {
    if (!this.isSessionActive) return;
    this.isPttPressed = true;
    this.$pttBtn.classList.add("active");
    if (!this.isMicActive) this._startMic();
    this.player.stop();
  }

  _pttUp() {
    if (!this.isPttPressed) return;
    this.isPttPressed = false;
    this.$pttBtn.classList.remove("active");
    if (this.ws && this.ws.readyState === WebSocket.OPEN && this.isSessionActive) {
      this.ws.send(JSON.stringify({ type: "end_asr" }));
    }
  }

  _onModeChange() {
    const prev = this.mode;
    this.mode = this.$modeSelect.value;
    if (prev !== this.mode && this.isMicActive) this._stopMic();
    this._refreshUI();
  }

  _setVolume(rms) {
    if (this.$volumeBar) this.$volumeBar.style.width = Math.min(rms * 400, 100) + "%";
  }

  /* ---------- Text input ---------- */

  _sendText() {
    const text = this.$textInput.value.trim();
    if (!text || !this.ws || !this.isSessionActive) return;
    this.ws.send(JSON.stringify({ type: "text_query", content: text }));
    this._addMsg("user", text);
    this.$textInput.value = "";
  }

  /* ---------- Chat bubbles ---------- */

  _ensureUserBubble() {
    if (!this._userBubble) {
      this._userBubble = this._addMsg("user", "...");
    }
  }

  _updateUserBubble(text, isInterim) {
    this._ensureUserBubble();
    if (!text) return;
    const el = this._userBubble.querySelector(".msg-text");
    el.textContent = text;
    if (!isInterim) this._userBubble.classList.add("final");
    this._scroll();
  }

  _finalizeUserBubble() {
    if (this._userBubble) {
      this._userBubble.classList.add("final");
      const el = this._userBubble.querySelector(".msg-text");
      if (el.textContent === "...") el.textContent = "(未识别到语音)";
      this._userBubble = null;
    }
  }

  _appendBotText(content) {
    if (!content) return;
    if (!this._botBubble) this._botBubble = this._addMsg("bot", "");
    const el = this._botBubble.querySelector(".msg-text");
    el.textContent += content;
    this._scroll();
  }

  _finalizeBotBubble() {
    if (this._botBubble) {
      this._botBubble.classList.add("final");
      this._botBubble = null;
    }
  }

  _addMsg(role, text) {
    const div = document.createElement("div");
    div.className = "message " + role;
    const label = role === "user" ? "你" : "豆包";
    div.innerHTML =
      `<span class="msg-role">${label}</span>` +
      `<span class="msg-text">${this._esc(text)}</span>`;
    this.$chatArea.appendChild(div);
    this._scroll();
    return div;
  }

  _addSystem(text) {
    const div = document.createElement("div");
    div.className = "message system";
    div.innerHTML = `<span class="msg-text">${this._esc(text)}</span>`;
    this.$chatArea.appendChild(div);
    this._scroll();
  }

  _scroll() { this.$chatArea.scrollTop = this.$chatArea.scrollHeight; }

  _esc(s) {
    const d = document.createElement("span");
    d.textContent = s;
    return d.innerHTML;
  }
}

/* ------------------------------------------------------------------ */
window.addEventListener("DOMContentLoaded", () => { window.app = new VoiceChat(); });
