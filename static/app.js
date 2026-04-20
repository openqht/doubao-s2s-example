/* ------------------------------------------------------------------ */
/*  Voice catalog keyed by model version (realtime dialogue).          */
/*  Custom S_ speakers registered via /api/voice/* are merged in at    */
/*  runtime so they show up in SC and SC2.0 dropdowns.                  */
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
/*  PCM audio player – plays Int16LE PCM chunks in sequence.           */
/*  Realtime dialogue uses 24 kHz; AST translate uses 16 kHz.          */
/* ------------------------------------------------------------------ */
class PCMPlayer {
  constructor(sampleRate = 24000) {
    this.sampleRate = sampleRate;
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

    const ab = this.ctx.createBuffer(1, float32.length, this.sampleRate);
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
    for (const s of this.sources) { try { s.stop(); } catch (_) {} }
    this.sources = [];
    this.nextTime = 0;
  }

  resume() {
    if (this.ctx && this.ctx.state === "suspended") this.ctx.resume();
  }
}

/* ------------------------------------------------------------------ */
/*  WAV helpers for voice-clone upload (browser recording → wav).      */
/*  (Currently unused: file input is the primary flow; kept for       */
/*  future recording support.)                                         */
/* ------------------------------------------------------------------ */

/* ------------------------------------------------------------------ */
/*  Main application                                                  */
/* ------------------------------------------------------------------ */
class VoiceApp {
  constructor() {
    this.scene = "realtime";             // "realtime" | "translate" | "voices"
    this.ws = null;
    this.player = new PCMPlayer(24000);

    // mic
    this.audioContext = null;
    this.workletNode = null;
    this.mediaStream = null;
    this.mode = "full_duplex";
    this.isConnected = false;
    this.isSessionActive = false;
    this.isMicActive = false;
    this.isPttPressed = false;

    // bubbles
    this._userBubble = null;
    this._botBubble = null;

    // translate subtitles
    this._srcFinalText = "";
    this._tgtFinalText = "";

    this.customVoices = [];

    this._bindUI();
    this._loadVoicesFromServer();
  }

  /* ---------- UI binding ---------- */

  _bindUI() {
    this.$status      = document.getElementById("status");
    this.$statusDot   = document.getElementById("status-dot");
    this.$chatArea    = document.getElementById("chat-area");
    this.$subtitles   = document.getElementById("subtitles-area");
    this.$subSource   = document.getElementById("subtitle-source");
    this.$subTarget   = document.getElementById("subtitle-target");
    this.$controlBar  = document.getElementById("control-bar");
    this.$connectBtn  = document.getElementById("btn-connect");
    this.$connectTranslateBtn = document.getElementById("btn-connect-translate");
    this.$micBtn      = document.getElementById("btn-mic");
    this.$pttBtn      = document.getElementById("btn-ptt");

    // realtime form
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

    // translate form
    this.$astMode     = document.getElementById("ast-mode");
    this.$srcLang     = document.getElementById("source-lang");
    this.$tgtLang     = document.getElementById("target-lang");
    this.$astSpeaker  = document.getElementById("ast-speaker");

    // voice clone form
    this.$cloneFile       = document.getElementById("clone-file");
    this.$cloneSpeakerId  = document.getElementById("clone-speaker-id");
    this.$cloneLabel      = document.getElementById("clone-label");
    this.$cloneText       = document.getElementById("clone-text");
    this.$cloneIclVersion = document.getElementById("clone-icl-version");
    this.$cloneModelType  = document.getElementById("clone-model-type");
    this.$cloneUploadBtn  = document.getElementById("btn-clone-upload");
    this.$cloneRefreshBtn = document.getElementById("btn-clone-refresh");
    this.$voicesArea      = document.getElementById("voices-area");
    this.$voicesList      = document.getElementById("voices-list");
    this.$voicesCount     = document.getElementById("voices-count");

    // scene tabs
    document.querySelectorAll(".scene-tab").forEach((btn) => {
      btn.onclick = () => this._switchScene(btn.dataset.scene);
    });

    this._populateVoices();
    this._applyModelCapabilities();
    this._suggestCloneSpeakerId();

    this.$connectBtn.onclick          = () => this._toggleConnection();
    this.$connectTranslateBtn.onclick = () => this._toggleConnection();
    this.$micBtn.onclick              = () => this._toggleMic();
    this.$sendBtn.onclick             = () => this._sendText();
    this.$modeSelect.onchange         = () => this._onModeChange();
    this.$modelSelect.onchange        = () => { this._populateVoices(); this._applyModelCapabilities(); };
    this.$speechRate.oninput          = () => { this.$speechRateVal.textContent = this.$speechRate.value; };
    this.$loudnessRate.oninput        = () => { this.$loudnessRateVal.textContent = this.$loudnessRate.value; };
    this.$textInput.onkeydown = (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); this._sendText(); }
    };

    this.$pttBtn.onmousedown  = () => this._pttDown();
    this.$pttBtn.onmouseup    = () => this._pttUp();
    this.$pttBtn.onmouseleave = () => { if (this.isPttPressed) this._pttUp(); };
    this.$pttBtn.ontouchstart = (e) => { e.preventDefault(); this._pttDown(); };
    this.$pttBtn.ontouchend   = (e) => { e.preventDefault(); this._pttUp(); };

    this.$cloneUploadBtn.onclick  = () => this._cloneUpload();
    this.$cloneRefreshBtn.onclick = () => this._cloneRefresh();
    this.$cloneIclVersion.onchange = () => {
      // Adjust default model_type to sensible value for the selected ICL version
      if (this.$cloneIclVersion.value === "2.0") this.$cloneModelType.value = "5";
      else this.$cloneModelType.value = "1";
    };

    this._refreshUI();
  }

  _switchScene(scene) {
    if (this.isConnected && scene !== this.scene) {
      this._addSystem("请先断开当前连接再切换场景");
      return;
    }
    this.scene = scene;
    document.querySelectorAll(".scene-tab").forEach((b) => {
      b.classList.toggle("active", b.dataset.scene === scene);
    });
    document.getElementById("panel-realtime").classList.toggle("hidden", scene !== "realtime");
    document.getElementById("panel-translate").classList.toggle("hidden", scene !== "translate");
    document.getElementById("panel-voices").classList.toggle("hidden", scene !== "voices");

    const isVoices    = scene === "voices";
    const isTranslate = scene === "translate";

    this.$chatArea.classList.toggle("hidden", isVoices);
    this.$subtitles.classList.toggle("hidden", !isTranslate);
    this.$voicesArea.classList.toggle("hidden", !isVoices);
    this.$controlBar.classList.toggle("hidden", isVoices);

    if (isVoices) this._cloneRefresh().catch(() => {});
    this._refreshUI();
  }

  _populateVoices() {
    const model = this.$modelSelect.value;
    const base = VOICES[model] || [];
    const customForModel = this.customVoices.filter((v) => {
      if (!v.speaker_id) return false;
      const code = Number(v.status_code || 0);
      // Only offer usable speakers (Success=2 / Active=4); surface them on SC-series models.
      if (!(code === 2 || code === 4)) return false;
      return model === "2.2.0.0" || model === "SC";
    });

    this.$voiceSelect.innerHTML = "";
    base.forEach((v) => this._appendVoiceOption(v.id, v.name));
    if (customForModel.length) {
      const sep = document.createElement("option");
      sep.disabled = true; sep.textContent = "—— 声音复刻 ——";
      this.$voiceSelect.appendChild(sep);
      customForModel.forEach((v) => this._appendVoiceOption(v.speaker_id, `${v.label || v.speaker_id} (${v.icl_version})`));
    }
  }

  _appendVoiceOption(id, name) {
    const o = document.createElement("option");
    o.value = id;
    o.textContent = name;
    this.$voiceSelect.appendChild(o);
  }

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

  _suggestCloneSpeakerId() {
    if (this.$cloneSpeakerId.value) return;
    const d = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    const rand = Math.random().toString(36).slice(2, 6);
    this.$cloneSpeakerId.value = `S_${d.getFullYear()}${pad(d.getMonth()+1)}${pad(d.getDate())}_${rand}`;
  }

  _refreshUI() {
    const alive = this.isConnected && this.isSessionActive;
    this.$statusDot.className = "status-dot " + (alive ? "online" : "offline");
    this.$status.textContent = alive
      ? (this.scene === "translate" ? "同传中" : "会话中")
      : this.isConnected ? "已连接" : "未连接";

    const btnLabel = this.scene === "translate"
      ? (this.isConnected ? "断开" : "连接并开始同传")
      : (this.isConnected ? "断开" : "连接");
    this.$connectBtn.textContent = this.isConnected ? "断开" : "连接";
    this.$connectBtn.className = "btn btn-block " + (this.isConnected ? "btn-danger" : "btn-primary");
    this.$connectTranslateBtn.textContent = btnLabel;
    this.$connectTranslateBtn.className = "btn btn-block " + (this.isConnected ? "btn-danger" : "btn-primary");

    const full = this.mode === "full_duplex";
    const isTranslate = this.scene === "translate";
    this.$micBtn.style.display = (!isTranslate && full) ? "" : "none";
    this.$pttBtn.style.display = (!isTranslate && !full) ? "" : "none";
    this.$micBtn.className = "btn mic-btn" + (this.isMicActive ? " active" : "");
    this.$micBtn.innerHTML = this.isMicActive
      ? '<span class="rec-dot"></span> 录音中'
      : "🎤 开始录音";

    const canInteract = alive;
    this.$micBtn.disabled = !canInteract;
    this.$pttBtn.disabled = !canInteract;
    this.$sendBtn.disabled = !canInteract || isTranslate;
    this.$textInput.disabled = !canInteract || isTranslate;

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
    this.$astMode.disabled        = settingsLocked;
    this.$srcLang.disabled        = settingsLocked;
    this.$tgtLang.disabled        = settingsLocked;
    this.$astSpeaker.disabled     = settingsLocked;
  }

  /* ---------- Connection ---------- */

  _toggleConnection() { this.isConnected ? this._disconnect() : this._connect(); }

  _connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const path = this.scene === "translate" ? "/translate" : "/ws";
    this.ws = new WebSocket(`${proto}//${location.host}${path}`);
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

    // Use output sample rate that matches the scene.
    this.player = new PCMPlayer(this.scene === "translate" ? 16000 : 24000);
    this._srcFinalText = "";
    this._tgtFinalText = "";
    if (this.$subSource) this.$subSource.textContent = "";
    if (this.$subTarget) this.$subTarget.textContent = "";
  }

  _disconnect() {
    this._stopMic();
    this.player.stop();
    if (this.ws) { this.ws.close(); this.ws = null; }
    this.isConnected = false;
    this.isSessionActive = false;
    this._refreshUI();
  }

  /* ---------- Session start ---------- */

  _startSession() {
    if (!this.ws) return;
    if (this.scene === "translate") {
      const cfg = {
        ast_mode: this.$astMode.value,
        source_language: this.$srcLang.value,
        target_language: this.$tgtLang.value,
        speaker_id: this.$astSpeaker.value || "",
        target_format: "pcm",
        target_rate: 16000,
      };
      this.ws.send(JSON.stringify({ type: "start_session", config: cfg }));
      this._addSystem(`启动同传: ${cfg.source_language} → ${cfg.target_language} (${cfg.ast_mode})`);
    } else {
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
    if (this.scene === "translate") return this._handleTranslateMsg(msg);
    return this._handleRealtimeMsg(msg);
  }

  _handleRealtimeMsg(msg) {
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
      case "tts_sentence_end":
      case "tts_ended":
      case "text_query_confirmed":
        break;

      case "usage":
        if (msg.usage) console.log("Token usage:", msg.usage);
        break;

      case "error":
        this._addSystem("⚠ " + (msg.message || "未知错误"));
        break;

      default:
        console.log("unhandled:", msg);
    }
  }

  _handleTranslateMsg(msg) {
    switch (msg.type) {
      case "ready":
        this._addSystem("服务端就绪");
        this._startSession();
        break;

      case "session_started":
        this.isSessionActive = true;
        this._addSystem("同传会话已启动");
        this._refreshUI();
        this._startMic();
        break;

      case "session_finished":
        this.isSessionActive = false;
        this._addSystem("同传会话已结束");
        this._refreshUI();
        break;

      case "source_start":
        break;
      case "source_text":
        this._renderSubtitle(this.$subSource, "_srcFinalText", msg.text, msg.final);
        break;
      case "translation_start":
        break;
      case "translation_text":
        this._renderSubtitle(this.$subTarget, "_tgtFinalText", msg.text, msg.final);
        break;

      case "tts_start":
      case "tts_sentence_end":
      case "tts_ended":
      case "audio_muted":
        break;

      case "error":
        this._addSystem("⚠ " + (msg.message || "未知错误"));
        break;

      default:
        console.log("unhandled(translate):", msg);
    }
  }

  _renderSubtitle($el, finalField, text, isFinal) {
    const prev = this[finalField] || "";
    if (isFinal) {
      const merged = (prev ? prev + " " : "") + (text || "");
      this[finalField] = merged;
      $el.innerHTML = this._esc(merged);
    } else {
      const interim = text || "";
      $el.innerHTML =
        this._esc(prev) +
        (prev && interim ? " " : "") +
        `<span class="interim">${this._esc(interim)}</span>`;
    }
    $el.scrollTop = $el.scrollHeight;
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
          if (this.ws && this.ws.readyState === WebSocket.OPEN && this.isSessionActive) {
            // In realtime-half-duplex, only send while PTT is pressed.
            // In translate mode we always send once the session is active.
            const canSend = this.scene === "translate"
              ? true
              : (this.mode === "full_duplex" || this.isPttPressed);
            if (canSend) this.ws.send(new Uint8Array(d.buffer));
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
    if (this.ws && this.ws.readyState === WebSocket.OPEN && this.isSessionActive && this.scene === "realtime") {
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

  /* ---------- Text input (realtime only) ---------- */

  _sendText() {
    const text = this.$textInput.value.trim();
    if (!text || !this.ws || !this.isSessionActive) return;
    this.ws.send(JSON.stringify({ type: "text_query", content: text }));
    this._addMsg("user", text);
    this.$textInput.value = "";
  }

  /* ---------- Chat bubbles ---------- */

  _ensureUserBubble() {
    if (!this._userBubble) this._userBubble = this._addMsg("user", "...");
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

  /* ---------- Voice clone ---------- */

  async _loadVoicesFromServer() {
    try {
      const r = await fetch("/api/voice/list");
      if (!r.ok) return;
      const data = await r.json();
      this.customVoices = data.items || [];
      this._populateVoices();
      if (this.scene === "voices") this._renderVoicesList();
    } catch (_) { /* best effort */ }
  }

  async _cloneRefresh() {
    try {
      const fd = new FormData();
      const r = await fetch("/api/voice/refresh", { method: "POST", body: fd });
      const data = await r.json().catch(() => ({}));
      if (!r.ok || !data.ok) {
        this._addSystem("刷新失败: " + (data.detail || r.statusText));
        return;
      }
      this.customVoices = data.items || [];
      this._populateVoices();
      this._renderVoicesList();
    } catch (err) {
      this._addSystem("刷新异常: " + err.message);
    }
  }

  async _cloneUpload() {
    const file = this.$cloneFile.files?.[0];
    if (!file) { alert("请选择一个参考音频文件"); return; }
    const speakerId = this.$cloneSpeakerId.value.trim();
    if (!speakerId) { alert("请填写 speaker_id"); return; }

    const fd = new FormData();
    fd.append("file", file);
    fd.append("speaker_id", speakerId);
    fd.append("text", this.$cloneText.value);
    fd.append("icl_version", this.$cloneIclVersion.value);
    fd.append("model_type", this.$cloneModelType.value);
    fd.append("label", this.$cloneLabel.value);

    this.$cloneUploadBtn.disabled = true;
    this.$cloneUploadBtn.textContent = "上传中...";
    try {
      const r = await fetch("/api/voice/upload", { method: "POST", body: fd });
      const data = await r.json().catch(() => ({}));
      if (!r.ok || data.ok === false) {
        const msg = data.detail || JSON.stringify(data.upstream || data);
        alert("注册失败: " + msg);
        return;
      }
      this.customVoices = data.items || [];
      this._populateVoices();
      this._renderVoicesList();
      this._addSystem(`已提交声纹注册: ${speakerId} (训练中，约需数十秒到几分钟)`);
      this._suggestCloneSpeakerId();
      this.$cloneFile.value = "";
    } catch (err) {
      alert("上传异常: " + err.message);
    } finally {
      this.$cloneUploadBtn.disabled = false;
      this.$cloneUploadBtn.textContent = "上传并注册";
    }
  }

  async _cloneDelete(speakerId) {
    if (!confirm(`从本地列表移除 ${speakerId}？(服务端不提供删除接口，仅本地清除)`)) return;
    const r = await fetch(`/api/voice/${encodeURIComponent(speakerId)}`, { method: "DELETE" });
    const data = await r.json().catch(() => ({}));
    if (r.ok) {
      this.customVoices = data.items || [];
      this._populateVoices();
      this._renderVoicesList();
    }
  }

  _renderVoicesList() {
    if (!this.$voicesList) return;
    this.$voicesCount.textContent = String(this.customVoices.length);
    this.$voicesList.innerHTML = "";
    if (this.customVoices.length === 0) {
      const empty = document.createElement("div");
      empty.className = "voices-empty";
      empty.textContent = "尚未注册声纹。切换到左侧上传参考音频开始。";
      this.$voicesList.appendChild(empty);
      return;
    }
    for (const v of this.customVoices) {
      this.$voicesList.appendChild(this._buildVoiceCard(v));
    }
  }

  _buildVoiceCard(v) {
    const card = document.createElement("div");
    card.className = "voice-card";
    const status = (v.status || "Unknown").toLowerCase();
    const badgeClass = `badge badge-${status}`;
    const label = v.label || v.speaker_id;
    card.innerHTML = `
      <div>
        <div class="v-label">${this._esc(label)}</div>
        <div class="v-sid">${this._esc(v.speaker_id)}</div>
      </div>
      <div class="v-actions">
        <span class="${badgeClass}">${this._esc(v.status || "Unknown")}</span>
      </div>
      <div class="v-meta">
        ICL ${this._esc(v.icl_version || "?")} · model_type=${this._esc(String(v.model_type ?? "?"))}
        ${v.reference_text ? ` · "${this._esc(v.reference_text).slice(0, 40)}${v.reference_text.length > 40 ? "…" : ""}"` : ""}
      </div>
      <div class="v-actions" style="grid-column:1 / -1; justify-content:flex-end">
        <button class="btn btn-sm" data-action="refresh">刷新</button>
        <button class="btn btn-sm btn-danger" data-action="delete">移除</button>
      </div>
    `;
    card.querySelector('[data-action="refresh"]').onclick = () => this._cloneRefresh();
    card.querySelector('[data-action="delete"]').onclick = () => this._cloneDelete(v.speaker_id);
    return card;
  }
}

/* ------------------------------------------------------------------ */
window.addEventListener("DOMContentLoaded", () => { window.app = new VoiceApp(); });
