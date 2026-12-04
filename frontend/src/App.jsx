import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle, Check, ChevronDown, Clock3, Download,
  History, Link2, LoaderCircle, Search, Settings, Trash2, X,
} from "lucide-react";

const API = import.meta.env.VITE_API_BASE_URL || "";
const VERIFICATION_KEY = "anydl-verification-session";
const CLIENT_KEY = "anydl-client-id";
let turnstileScriptPromise;

function getClientId() {
  let clientId = localStorage.getItem(CLIENT_KEY);
  if (!clientId) {
    clientId = crypto.randomUUID();
    localStorage.setItem(CLIENT_KEY, clientId);
  }
  return clientId;
}

function loadTurnstileScript() {
  if (window.turnstile) return Promise.resolve();
  if (!turnstileScriptPromise) {
    turnstileScriptPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      script.async = true;
      script.defer = true;
      script.onload = resolve;
      script.onerror = () => reject(new Error("Could not load Cloudflare Turnstile."));
      document.head.appendChild(script);
    }).catch((error) => {
      turnstileScriptPromise = null;
      throw error;
    });
  }
  return turnstileScriptPromise;
}

function CaptchaGate({config, configError, message, onVerified}) {
  const widgetRef = useRef(null);
  const [verificationError, setVerificationError] = useState("");
  const [verifying, setVerifying] = useState(false);

  useEffect(() => {
    if (!config?.configured || !config.site_key) return undefined;
    if (config.test_mode) {
      let active = true;
      setVerifying(true);
      fetch(`${API}/api/captcha/verify`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({token: "local-test", client_id: getClientId()}),
      })
        .then(async (response) => {
          const data = await response.json();
          if (!response.ok) throw new Error(data.detail || "Local CAPTCHA test failed.");
          if (active) onVerified(data.session_token);
        })
        .catch((error) => {
          if (active) setVerificationError(error.message || "Local CAPTCHA test failed.");
        })
        .finally(() => {
          if (active) setVerifying(false);
        });
      return () => { active = false; };
    }
    let active = true;
    let widgetId;

    loadTurnstileScript().then(() => {
      if (!active || !widgetRef.current) return;
      widgetId = window.turnstile.render(widgetRef.current, {
        sitekey: config.site_key,
        action: "anydl",
        callback: async (token) => {
          setVerifying(true);
          setVerificationError("");
          try {
            const response = await fetch(`${API}/api/captcha/verify`, {
              method: "POST",
              headers: {"Content-Type": "application/json"},
              body: JSON.stringify({token, client_id: getClientId()}),
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.detail || "CAPTCHA verification failed.");
            onVerified(data.session_token);
          } catch (error) {
            setVerificationError(error.message || "CAPTCHA verification failed. Please try again.");
            setVerifying(false);
            if (widgetId) window.turnstile.reset(widgetId);
          }
        },
        "error-callback": (errorCode) => {
          setVerificationError(
            errorCode === "110200"
              ? "Cloudflare does not authorize this hostname. Add localhost (and 127.0.0.1 if used) to this widget's Hostname Management, then reload."
              : `The CAPTCHA challenge failed to load (Turnstile error ${errorCode || "unknown"}). Please try again.`,
          );
          setVerifying(false);
        },
        "expired-callback": () => {
          setVerificationError("The CAPTCHA challenge expired. Complete it again.");
          setVerifying(false);
        },
      });
    }).catch((error) => {
      if (active) setVerificationError(error.message);
    });

    return () => {
      active = false;
      if (widgetId && window.turnstile) window.turnstile.remove(widgetId);
    };
  }, [config, onVerified]);

  return (
    <div className="captcha-backdrop">
      <section className="panel captcha-panel" role="dialog" aria-modal="true" aria-labelledby="captcha-title">
        <div className="eyebrow">Security check</div>
        <h2 id="captcha-title">Verify to continue</h2>
        <p>Complete this check once per browser session before analyzing or downloading media.</p>
        {message && <div className="captcha-notice" role="status">{message}</div>}
        {!config && !configError && <p className="captcha-status">Loading verification settings…</p>}
        {configError && <div className="captcha-error" role="alert">{configError}</div>}
        {config && !config.configured && (
          <div className="captcha-error" role="alert">
            CAPTCHA is not configured. Copy <code>.env.example</code> to <code>.env</code>, add the Turnstile site and secret keys, then restart AnyDL.
          </div>
        )}
        {config?.configured && (
          <>
            {config.test_mode && <div className="captcha-notice" role="status">Local test mode: CAPTCHA verification is disabled for loopback development only.</div>}
            <div className="captcha-widget" ref={widgetRef} />
            {verifying && <p className="captcha-status">Verifying…</p>}
            {verificationError && <div className="captcha-error" role="alert">{verificationError}</div>}
          </>
        )}
      </section>
    </div>
  );
}

function formatBytes(bytes) {
  if (!bytes) return "Unknown";
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(bytes > 1024 ** 3 ? 1 : 0)} MB`;
}

function duration(seconds) {
  if (!seconds) return "Live";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}

function Header({ page, setPage }) {
  return (
    <header className="topbar">
      <button className="brand" onClick={() => setPage("home")} aria-label="Open home">
        <span className="brand-mark"><Download size={17} /></span>
        <span>AnyDL</span>
      </button>
      <nav aria-label="Main navigation">
        <button className={page === "history" ? "active" : ""} onClick={() => setPage("history")}><History size={16} /> History</button>
        <button className={page === "settings" ? "active" : ""} onClick={() => setPage("settings")}><Settings size={16} /> Settings</button>
      </nav>
    </header>
  );
}

function QualitySelect({ media, formatId, setFormatId, container, setContainer, quality, setQuality }) {
  const videoFormats = useMemo(() => {
    const map = new Map();
    (media?.formats || []).filter((f) => f.has_video).forEach((f) => {
      const key = `${f.height || "unknown"}-${f.video_codec || "unknown"}-${f.fps || ""}`;
      if (!map.has(key) || (f.filesize || 0) > (map.get(key).filesize || 0)) map.set(key, f);
    });
    return Array.from(map.values()).sort((a, b) => (b.height || 0) - (a.height || 0));
  }, [media]);

  return (
    <section className="panel format-panel">
      <div className="panel-heading">
        <div>
          <div className="eyebrow">Output</div>
          <h2>Quality and format</h2>
        </div>
      </div>
      <div className="segmented" role="tablist" aria-label="Media type">
        <button className={quality === "audio" ? "" : "selected"} onClick={() => setQuality("video")}>Video</button>
        <button className={quality === "audio" ? "selected" : ""} onClick={() => setQuality("audio")}>Audio</button>
      </div>

      {quality !== "audio" ? (
        <>
          <label className="field-label" htmlFor="quality">Video quality</label>
          <select id="quality" value={formatId || "best"} onChange={(e) => setFormatId(e.target.value === "best" ? null : e.target.value)}>
            <option value="best">Best available</option>
            {videoFormats.map((format) => (
              <option key={format.format_id} value={format.format_id}>
                {format.height ? `${format.height}p` : "Unknown resolution"} · {format.video_codec || "Unknown codec"}{format.hdr ? " · HDR" : ""}{format.fps ? ` · ${format.fps} FPS` : ""}
              </option>
            ))}
          </select>
          <div className="field-grid">
            <div>
              <label className="field-label" htmlFor="container">Container</label>
              <select id="container" value={container} onChange={(e) => setContainer(e.target.value)}>
                <option>mp4</option><option>mkv</option><option>webm</option>
              </select>
            </div>
            <div>
              <label className="field-label">Estimated size</label>
              <div className="value-box">{formatBytes(formatId ? videoFormats.find((f) => f.format_id === formatId)?.filesize : null)}</div>
            </div>
          </div>
        </>
      ) : (
        <div className="field-grid">
          <div>
            <label className="field-label" htmlFor="audio-format">Audio format</label>
            <select id="audio-format" value={container} onChange={(e) => setContainer(e.target.value)}>
              <option value="m4a">M4A</option><option value="mp3">MP3</option><option value="opus">Opus</option><option value="flac">FLAC</option><option value="wav">WAV</option>
            </select>
          </div>
          <div>
            <label className="field-label">Quality</label>
            <div className="value-box">Source quality (192 kbps conversion)</div>
          </div>
        </div>
      )}
      {quality === "audio" && container === "mp3" && (
        <div className="note"><InfoIcon /> MP3 conversion may be from a lower-bitrate source. Conversion does not improve quality.</div>
      )}
    </section>
  );
}

function InfoIcon() {
  return <AlertTriangle size={15} />;
}

function Advanced({ media, advanced, setAdvanced }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="panel advanced">
      <button className="disclosure" onClick={() => setOpen(!open)} aria-expanded={open}>
        Advanced options <ChevronDown size={17} className={open ? "rotated" : ""} />
      </button>
      {open && (
        <div className="advanced-content">
          <label><input type="checkbox" checked={advanced.embedThumbnail} onChange={(e) => setAdvanced({...advanced, embedThumbnail: e.target.checked})} /> Embed thumbnail</label>
          <label><input type="checkbox" checked={advanced.writeMetadata} onChange={(e) => setAdvanced({...advanced, writeMetadata: e.target.checked})} /> Write metadata</label>
          <label><input type="checkbox" checked={advanced.embedChapters} onChange={(e) => setAdvanced({...advanced, embedChapters: e.target.checked})} /> Embed chapters</label>
          <label><input type="checkbox" checked={advanced.embedSubtitles} onChange={(e) => setAdvanced({...advanced, embedSubtitles: e.target.checked})} /> Embed subtitles</label>
          {media?.subtitles?.length > 0 && (
            <label className="subtitle-language">Subtitle language
              <select value={advanced.subtitleLanguages[0] || ""} onChange={(e) => setAdvanced({...advanced, subtitleLanguages: e.target.value ? [e.target.value] : []})}>
                <option value="">Not selected</option>
                {media.subtitles.map((language) => <option key={language}>{language}</option>)}
              </select>
            </label>
          )}
        </div>
      )}
    </section>
  );
}

function App() {
  const [page, setPage] = useState("home");
  const [url, setUrl] = useState("");
  const [media, setMedia] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState("");
  const [mode, setMode] = useState("video");
  const [formatId, setFormatId] = useState(null);
  const [container, setContainer] = useState("mp4");
  const [advanced, setAdvanced] = useState({embedThumbnail: true, writeMetadata: true, embedChapters: false, embedSubtitles: false, subtitleLanguages: []});
  const [jobs, setJobs] = useState([]);
  const [history, setHistory] = useState([]);
  const [toast, setToast] = useState("");
  const [theme, setTheme] = useState(localStorage.getItem("anydl-theme") || "light");
  const [system, setSystem] = useState(null);
  const [captchaConfig, setCaptchaConfig] = useState(null);
  const [captchaConfigError, setCaptchaConfigError] = useState("");
  const [verificationToken, setVerificationToken] = useState(() => sessionStorage.getItem(VERIFICATION_KEY) || "");
  const [verificationMessage, setVerificationMessage] = useState("");

  const handleVerified = useCallback((token) => {
    sessionStorage.setItem(VERIFICATION_KEY, token);
    setVerificationMessage("");
    setVerificationToken(token);
  }, []);

  async function authorizedFetch(url, options = {}) {
    const headers = new Headers(options.headers || {});
    if (verificationToken) {
      headers.set("X-AnyDL-Verification", verificationToken);
      headers.set("X-AnyDL-Client", getClientId());
    }
    const response = await fetch(url, {...options, headers});
    if (response.status === 401) {
      sessionStorage.removeItem(VERIFICATION_KEY);
      setVerificationToken("");
      setVerificationMessage("Your verification session expired. Complete the check again.");
    }
    return response;
  }

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("anydl-theme", theme);
  }, [theme]);

  useEffect(() => {
    fetch(`${API}/api/captcha/config`)
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Could not load CAPTCHA settings.");
        setCaptchaConfig(data);
      })
      .catch((loadError) => setCaptchaConfigError(loadError.message));
  }, []);

  useEffect(() => {
    const load = async () => {
      try {
        const [historyResponse, systemResponse] = await Promise.all([
          verificationToken ? authorizedFetch(`${API}/api/downloads`) : Promise.resolve(null),
          fetch(`${API}/api/system/status`),
        ]);
        if (historyResponse?.ok) {
          const items = await historyResponse.json();
          setHistory(items);
          setJobs(items
            .filter((item) => !["completed", "failed", "cancelled"].includes(item.status) || item.file_available)
            .map((item) => ({
              ...item,
              job_id: item.id,
              percentage: item.status === "completed" ? 100 : 0,
            })));
        }
        setSystem(await systemResponse.json());
      } catch {
        setError("The AnyDL service could not be reached. Check your connection and try again.");
      }
    };
    load();
  }, [verificationToken]);

  useEffect(() => {
    if (!verificationToken || jobs.length === 0) return undefined;
    const timer = setInterval(async () => {
      const activeJobs = jobs.filter((job) => !["completed", "failed", "cancelled"].includes(job.status));
      await Promise.all(activeJobs.map(async (job) => {
        try {
          const response = await authorizedFetch(`${API}/api/download/${job.job_id}`);
          if (!response.ok) return;
          const update = await response.json();
          setJobs((current) => current.map((item) => item.job_id === update.job_id ? {...item, ...update} : item));
        } catch {
          setError("Connection interrupted while checking download progress.");
        }
      }));
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, [jobs, verificationToken]);

  useEffect(() => {
    if (!toast) return;
    const timeout = setTimeout(() => setToast(""), 2600);
    return () => clearTimeout(timeout);
  }, [toast]);

  async function analyze() {
    if (!url.trim()) {
      setError("Paste a media URL first.");
      return;
    }
    setAnalyzing(true);
    setError("");
    setMedia(null);
    try {
      const response = await authorizedFetch(`${API}/api/analyze`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({url: url.trim()}),
      });
      const data = await response.json();
      if (!response.ok) {
        setError(data.detail || "Could not analyze this media URL.");
        return;
      }
      if (data.error) setError(data.error);
      else setMedia(data);
    } catch {
      setError("Could not reach the media analysis service.");
    } finally {
      setAnalyzing(false);
    }
  }

  async function startDownload() {
    if (!media) return;
    setError("");
    try {
      const response = await authorizedFetch(`${API}/api/download`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          url,
          media_type: mode,
          format_id: formatId,
          container,
          audio_format: mode === "audio" ? container : null,
          subtitle_languages: advanced.subtitleLanguages,
          embed_subtitles: advanced.embedSubtitles,
          embed_thumbnail: advanced.embedThumbnail,
          write_metadata: advanced.writeMetadata,
          embed_chapters: advanced.embedChapters,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        setError(data.detail || "Could not start the download.");
        return;
      }
      setJobs((current) => [{...data, title: media.title, status: "queued", percentage: 0, file_available: false}, ...current]);
      setToast("Download started");
    } catch {
      setError("Could not start the download.");
    }
  }

  async function refreshHistory() {
    const response = await authorizedFetch(`${API}/api/downloads`);
    if (response.ok) setHistory(await response.json());
  }

  async function cancelDownload(jobId) {
    try {
      const response = await authorizedFetch(`${API}/api/download/${jobId}/cancel`, {method: "POST"});
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not cancel this download.");
      setJobs((current) => current.map((job) => job.job_id === jobId ? {...job, status: "cancelling"} : job));
    } catch (cancelError) {
      setError(cancelError.message || "Could not cancel this download.");
    }
  }

  async function saveDownload(job) {
    try {
      const response = await authorizedFetch(`${API}/api/download/${job.job_id}/ticket`, {method: "POST"});
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not prepare this download.");
      setJobs((current) => current.map((item) => item.job_id === job.job_id ? {...item, file_available: false} : item));
      window.location.assign(`${API}/api/download/file?ticket=${encodeURIComponent(data.ticket)}`);
    } catch (downloadError) {
      setError(downloadError.message || "Could not prepare this download.");
    }
  }

  useEffect(() => {
    if (page === "history" && verificationToken) refreshHistory();
  }, [page, verificationToken]);

  return (
    <>
      <Header page={page} setPage={setPage} />
      {toast && <div className="toast" role="status"><Check size={15} /> {toast}</div>}
      <main>
        {error && page !== "home" && (
          <div className="workspace">
            <section className="error-panel" role="alert">
              <AlertTriangle size={18} />
              <div><strong>Unable to continue</strong><p>{error}</p></div>
              <button className="icon-button" onClick={() => setError("")} aria-label="Dismiss error"><X size={16} /></button>
            </section>
          </div>
        )}
        {page === "home" && (
          <div className="workspace">
            <div className="workspace-title">
              <div className="eyebrow">Media workspace</div>
              <h1>Download media at its best available quality.</h1>
              <p>Paste a media URL to inspect available formats and audio streams.</p>
            </div>

            <section className="panel url-panel">
              <label htmlFor="media-url">Media URL</label>
              <div className="url-row">
                <div className="input-wrap">
                  <Link2 size={17} />
                  <input id="media-url" value={url} onChange={(e) => setUrl(e.target.value)} onKeyDown={(e) => e.key === "Enter" && analyze()}
                    placeholder="https://..." autoComplete="url" />
                  {url && <button className="icon-button" onClick={() => {setUrl(""); setMedia(null); setError("");}} aria-label="Clear URL"><X size={16} /></button>}
                </div>
                <button className="primary" onClick={analyze} disabled={analyzing}>
                  {analyzing ? <LoaderCircle className="spin" size={17} /> : <Search size={17} />}
                  {analyzing ? "Analyzing" : "Analyze"}
                </button>
              </div>
              <div className="supported">Video · Audio · Playlists · Subtitles</div>
              <p className="legal-notice">Only download media you are authorized to save and use. Respect copyright laws and the source platform's terms.</p>
            </section>

            {error && (
              <section className="error-panel" role="alert">
                <AlertTriangle size={18} />
                <div><strong>Unable to continue</strong><p>{error}</p></div>
                <button className="icon-button" onClick={() => setError("")} aria-label="Dismiss error"><X size={16} /></button>
              </section>
            )}

            {media && (
              <section className="panel media-panel">
                {media.thumbnail && <img src={media.thumbnail} alt="" />}
                <div className="media-info">
                  <div className="eyebrow">{media.platform || "Media source"}{media.playlist ? " · Playlist" : ""}</div>
                  <h2>{media.title}</h2>
                  <div className="metadata">
                    {media.uploader && <span>{media.uploader}</span>}
                    {media.duration && <span><Clock3 size={14} /> {duration(media.duration)}</span>}
                    {media.upload_date && <span>{media.upload_date}</span>}
                    {media.live && <span className="live">Live</span>}
                  </div>
                </div>
              </section>
            )}

            {media && (
              <div className="controls-layout">
                <QualitySelect media={media} formatId={formatId} setFormatId={setFormatId} container={container}
                  setContainer={setContainer} quality={mode} setQuality={(value) => {setMode(value); setContainer(value === "audio" ? "m4a" : "mp4");}} />
                <div className="download-column">
                  <Advanced media={media} advanced={advanced} setAdvanced={setAdvanced} />
                  <button className="download-button" onClick={startDownload}>
                    <Download size={18} /> Download
                  </button>
                </div>
              </div>
            )}

            {jobs.length > 0 && (
              <section className="panel queue-panel">
                <div className="panel-heading"><div><div className="eyebrow">Activity</div><h2>Download queue</h2></div></div>
                {jobs.map((job) => (
                  <div className="queue-row" key={job.job_id}>
                    <div className="queue-main">
                      <strong>{job.title || "Preparing download"}</strong>
                      <span>{job.status === "completed" ? "Completed" : job.status === "failed" ? job.error : job.status}</span>
                    </div>
                    <div className="progress-track"><div style={{width: `${job.percentage || 0}%`}} /></div>
                    {job.status === "downloading" && (
                      <div className="progress-meta">
                        <span>{formatBytes(job.downloaded_bytes)} / {formatBytes(job.total_bytes)}</span>
                        <span>{job.speed ? `${formatBytes(job.speed)}/s` : ""}{job.eta != null ? ` · ETA ${job.eta}s` : ""}</span>
                      </div>
                    )}
                    {job.status === "completed" && job.file_available && <button className="secondary save-button" onClick={() => saveDownload(job)}><Download size={15} /> Save to device</button>}
                    {!["completed", "failed", "cancelled", "cancelling"].includes(job.status) && <button className="secondary cancel-button" onClick={() => cancelDownload(job.job_id)}>Cancel</button>}
                  </div>
                ))}
              </section>
            )}
          </div>
        )}

        {page === "history" && (
          <div className="workspace">
            <div className="page-heading"><div><div className="eyebrow">Library</div><h1>Download history</h1></div></div>
            <div className="history-tools">
              <div className="history-search"><Search size={16} /><input placeholder="Search downloads" /></div>
              <button className="secondary clear-history" disabled={!history.length} onClick={async () => {
                const response = await authorizedFetch(`${API}/api/downloads`, {method: "DELETE"});
                const data = await response.json();
                if (!response.ok) setError(data.detail || "Could not clear download history.");
                else {
                  setHistory([]);
                  setJobs([]);
                }
              }}><Trash2 size={15} /> Clear history</button>
            </div>
            <section className="history-table">
              <div className="history-header"><span>Title</span><span>Format</span><span>Status</span><span>Date</span><span></span></div>
              {history.length === 0 && <div className="empty-state">No downloads yet.</div>}
              {history.map((item) => (
                <div className="history-row" key={item.id}>
                  <strong>{item.title}</strong>
                  <span>{item.media_type} · {item.container || "source"}</span>
                  <span className={`status ${item.status}`}>{item.status}</span>
                  <span>{item.created_at}</span>
                  <button className="icon-button" aria-label="Delete history item" onClick={async () => {
                    await authorizedFetch(`${API}/api/downloads/${item.id}`, {method:"DELETE"});
                    refreshHistory();
                  }}><Trash2 size={16} /></button>
                </div>
              ))}
            </section>
          </div>
        )}

        {page === "settings" && (
          <div className="workspace settings-workspace">
            <div className="page-heading"><div><div className="eyebrow">Preferences</div><h1>Settings</h1></div></div>
            <section className="panel settings-section">
              <h2>Appearance</h2>
              <label className="setting-row"><span><strong>Theme</strong><small>Choose the interface appearance</small></span>
                <select value={theme} onChange={(e) => setTheme(e.target.value)}><option value="light">Light</option><option value="dark">Dark</option><option value="system">System</option></select>
              </label>
            </section>
            <section className="panel settings-section">
              <h2>System</h2>
              <div className="setting-row"><span><strong>yt-dlp</strong><small>Version {system?.ytdlp?.version || "Loading..."}</small></span><span className="ok"><Check size={15} /> Installed</span></div>
              <div className="setting-row"><span><strong>FFmpeg</strong><small>{system?.ffmpeg?.version || "Checking..."}</small></span>
                <span className={system?.ffmpeg?.installed ? "ok" : "warn"}>{system?.ffmpeg?.installed ? <><Check size={15} /> Installed</> : <><AlertTriangle size={15} /> Not detected</>}</span>
              </div>
              <div className="setting-row"><span><strong>File delivery</strong><small>Downloads stream to your device; temporary server files are cleaned up.</small></span></div>
            </section>
          </div>
        )}
      </main>
      {!verificationToken && (
        <CaptchaGate
          config={captchaConfig}
          configError={captchaConfigError}
          message={verificationMessage}
          onVerified={handleVerified}
        />
      )}
    </>
  );
}

export default App;
