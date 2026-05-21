import React, { useState, useCallback } from 'react';
import VideoUpload from './components/VideoUpload';
import ProgressBar from './components/ProgressBar';
import RecapDisplay from './components/RecapDisplay';
import DownloadButtons from './components/DownloadButtons';
import { uploadVideo, processVideo, pollForResult, reprocessVideo } from './api';

const PROVIDERS = {
  openai: {
    name: 'OpenAI',
    keyPlaceholder: 'sk-proj-...',
    defaultModel: 'gpt-4o',
    models: ['gpt-4o', 'gpt-4o-mini', 'gpt-4-turbo', 'gpt-3.5-turbo'],
    needsGroqKey: false,
    color: '#10a37f',
  },
  openrouter: {
    name: 'OpenRouter',
    keyPlaceholder: 'sk-or-...',
    defaultModel: 'google/gemini-2.5-flash',
    models: [
      'google/gemini-2.5-flash',
      'google/gemini-3-flash-preview',
      'z-ai/glm-5.1',
      'anthropic/claude-sonnet-4.6',
      'openai/gpt-4o',
      'openai/gpt-5',
      'google/gemini-2.5-pro',
      'deepseek/deepseek-v4-flash',
      'nvidia/nemotron-3-super-120b-a12b:free',
      'arcee-ai/trinity-large-thinking:free',
      'deepseek/deepseek-v4-flash:free',
    ],
    needsGroqKey: true,
    color: '#6366f1',
  },
};

function App() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [fileId, setFileId] = useState(null);
  const [status, setStatus] = useState('idle');
  const [processingStatus, setProcessingStatus] = useState('');
  const [uploadProgress, setUploadProgress] = useState(0);
  const [serverProgress, setServerProgress] = useState(null);
  const [recap, setRecap] = useState(null);
  const [recapTh, setRecapTh] = useState(null);
  const [recapEn, setRecapEn] = useState(null);
  const [transcript, setTranscript] = useState(null);
  const [error, setError] = useState('');

  // API Config
  const [provider, setProvider] = useState('openai');
  const [apiKey, setApiKey] = useState('');
  const [groqKey, setGroqKey] = useState('');
  const [model, setModel] = useState(PROVIDERS.openai.defaultModel);
  const [showApiConfig, setShowApiConfig] = useState(true);

  // Re-processing state
  const [isReprocessing, setIsReprocessing] = useState(false);
  const [showReprocessConfig, setShowReprocessConfig] = useState(false);

  const handleFileSelect = useCallback((file) => {
    setSelectedFile(file);
    setError('');
    setFileId(null);
    setRecap(null);
    setRecapTh(null);
    setRecapEn(null);
    setTranscript(null);
    setStatus('idle');
  }, []);

  const handleProviderChange = useCallback((newProvider) => {
    setProvider(newProvider);
    setModel(PROVIDERS[newProvider].defaultModel);
    setApiKey('');
    setGroqKey('');
  }, []);

  const handleStart = useCallback(async () => {
    if (!selectedFile) return;
    if (!apiKey.trim()) {
      setError('Please enter your API key');
      return;
    }

    // Validate API key format matches selected provider
    const trimmedKey = apiKey.trim();
    const isOpenRouterKey = trimmedKey.startsWith('sk-or-');
    const isOpenAIKey = trimmedKey.startsWith('sk-') && !isOpenRouterKey;

    if (provider === 'openai' && isOpenRouterKey) {
      setError('This appears to be an OpenRouter API key (sk-or-...). Please use an OpenAI API key or switch the provider to OpenRouter.');
      return;
    }
    if (provider === 'openrouter' && !isOpenRouterKey) {
      setError('OpenRouter requires an OpenRouter API key (starts with sk-or-...). Please check your API key.');
      return;
    }
    if (provider === 'openai' && !isOpenAIKey) {
      setError('The API key format doesn\'t match OpenAI. OpenAI keys typically start with "sk-". Please verify your key.');
      return;
    }

    if (provider === 'openrouter') {
      if (!groqKey.trim()) {
        setError('OpenRouter requires a Groq API key (free) for Whisper transcription. Get one at https://console.groq.com');
        return;
      }
      if (!groqKey.trim().startsWith('gsk_')) {
        setError('The Groq API key format is invalid. Groq keys start with "gsk_". Get one at https://console.groq.com');
        return;
      }
    }

    setError('');
    setStatus('uploading');
    setUploadProgress(0);
    setServerProgress(null);
    setProcessingStatus('uploaded');

    try {
      // Step 1: Upload
      const uploadResult = await uploadVideo(selectedFile, (progress) => {
        setUploadProgress(progress);
      });

      const uploadedFileId = uploadResult.file_id;
      setFileId(uploadedFileId);
      setStatus('processing');
      setProcessingStatus('uploaded');

      // Step 2: Start processing with API config
      await processVideo(uploadedFileId, {
        apiKey: apiKey.trim(),
        provider,
        model: model || undefined,
        groqKey: provider === 'openrouter' ? groqKey.trim() : undefined,
      });

      // Step 3: Poll for results
      const result = await pollForResult(
        uploadedFileId,
        (newStatus) => {
          setProcessingStatus(newStatus);
        },
        (newProgress) => {
          setServerProgress(newProgress);
        },
        3000
      );

      setRecap(result.recap);
      setRecapTh(result.recap_th || null);
      setRecapEn(result.recap_en || null);
      setTranscript(result.transcript);
      setStatus('completed');
      setProcessingStatus('completed');
      setServerProgress(null);
    } catch (err) {
      console.error('Processing error:', err);
      setStatus('failed');
      setProcessingStatus('failed');
      setError(err.response?.data?.detail || err.message || 'An unexpected error occurred');
    }
  }, [selectedFile, apiKey, groqKey, provider, model]);

  const handleReprocess = useCallback(async () => {
    if (!fileId) return;
    if (!apiKey.trim()) {
      setError('Please enter your API key');
      return;
    }

    // Validate API key format
    const trimmedKey = apiKey.trim();
    const isOpenRouterKey = trimmedKey.startsWith('sk-or-');
    const isOpenAIKey = trimmedKey.startsWith('sk-') && !isOpenRouterKey;

    if (provider === 'openai' && isOpenRouterKey) {
      setError('This appears to be an OpenRouter API key (sk-or-...). Please use an OpenAI API key or switch the provider to OpenRouter.');
      return;
    }
    if (provider === 'openrouter' && !isOpenRouterKey) {
      setError('OpenRouter requires an OpenRouter API key (starts with sk-or-...). Please check your API key.');
      return;
    }
    if (provider === 'openai' && !isOpenAIKey) {
      setError('The API key format doesn\'t match OpenAI. OpenAI keys typically start with "sk-". Please verify your key.');
      return;
    }

    if (provider === 'openrouter') {
      if (!groqKey.trim()) {
        setError('OpenRouter requires a Groq API key (free) for Whisper transcription. Get one at https://console.groq.com');
        return;
      }
      if (!groqKey.trim().startsWith('gsk_')) {
        setError('The Groq API key format is invalid. Groq keys start with "gsk_". Get one at https://console.groq.com');
        return;
      }
    }

    setError('');
    setIsReprocessing(true);
    setShowReprocessConfig(false);
    setStatus('processing');
    setProcessingStatus('summarizing');
    setServerProgress(null);

    try {
      await reprocessVideo(fileId, {
        apiKey: apiKey.trim(),
        provider,
        model: model || undefined,
        groqKey: provider === 'openrouter' ? groqKey.trim() : undefined,
        reTranscribe: false,
      });

      const result = await pollForResult(
        fileId,
        (newStatus) => {
          setProcessingStatus(newStatus);
        },
        (newProgress) => {
          setServerProgress(newProgress);
        },
        3000
      );

      setRecap(result.recap);
      setRecapTh(result.recap_th || null);
      setRecapEn(result.recap_en || null);
      setTranscript(result.transcript);
      setStatus('completed');
      setProcessingStatus('completed');
      setServerProgress(null);
    } catch (err) {
      console.error('Re-processing error:', err);
      setStatus('failed');
      setProcessingStatus('failed');
      setError(err.response?.data?.detail || err.message || 'An unexpected error occurred');
    } finally {
      setIsReprocessing(false);
    }
  }, [fileId, apiKey, groqKey, provider, model]);

  const handleReset = useCallback(() => {
    setSelectedFile(null);
    setFileId(null);
    setStatus('idle');
    setProcessingStatus('');
    setUploadProgress(0);
    setServerProgress(null);
    setRecap(null);
    setRecapTh(null);
    setRecapEn(null);
    setTranscript(null);
    setError('');
    setIsReprocessing(false);
    setShowReprocessConfig(false);
  }, []);

  const currentProvider = PROVIDERS[provider];
  const isProcessing = status === 'uploading' || status === 'processing';

  return (
    <div className="app">
      {/* Animated background */}
      <div className="bg-gradient" />
      <div className="bg-grid" />

      {/* Header */}
      <header className="app-header">
        <div className="header-inner">
          <div className="logo-group">
            <div className="logo-icon">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 2L2 7l10 5 10-5-10-5z" />
                <path d="M2 17l10 5 10-5" />
                <path d="M2 12l10 5 10-5" />
              </svg>
            </div>
            <div>
              <h1>Meeting Recap</h1>
              <p className="header-subtitle">AI-powered meeting summarizer • สรุปการประชุมด้วย AI</p>
            </div>
          </div>
          <button
            className={`config-toggle ${showApiConfig ? 'active' : ''}`}
            onClick={() => setShowApiConfig(!showApiConfig)}
            title="API Configuration"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
            </svg>
          </button>
        </div>
      </header>

      <main className="app-main">
        {/* API Configuration Panel */}
        {showApiConfig && (
          <section className="section api-config-section">
            <div className="config-card">
              <div className="config-card-header">
                <h3>
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                    <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                  </svg>
                  API Configuration
                </h3>
              </div>

              <div className="config-body">
                {/* Provider Selection */}
                <div className="config-field">
                  <label>Provider</label>
                  <div className="provider-tabs">
                    {Object.entries(PROVIDERS).map(([key, info]) => (
                      <button
                        key={key}
                        className={`provider-tab ${provider === key ? 'active' : ''}`}
                        onClick={() => handleProviderChange(key)}
                        style={{ '--provider-color': info.color }}
                        disabled={isProcessing}
                      >
                        <span className="provider-dot" />
                        {info.name}
                      </button>
                    ))}
                  </div>
                </div>

                {/* API Key */}
                <div className="config-field">
                  <label htmlFor="api-key-input">
                    {currentProvider.name} API Key
                  </label>
                  <div className="input-wrapper">
                    <input
                      id="api-key-input"
                      type="password"
                      className="config-input"
                      placeholder={currentProvider.keyPlaceholder}
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                      disabled={isProcessing}
                      autoComplete="off"
                    />
                    <span className="input-icon">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                        <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                      </svg>
                    </span>
                  </div>
                </div>

                {/* Groq key for transcription when using OpenRouter */}
                {provider === 'openrouter' && (
                  <div className="config-field">
                    <label htmlFor="groq-key-input">
                      Groq API Key <span className="label-hint">(free, for Whisper transcription)</span>
                    </label>
                    <div className="input-wrapper">
                      <input
                        id="groq-key-input"
                        type="password"
                        className="config-input"
                        placeholder="gsk_..."
                        value={groqKey}
                        onChange={(e) => setGroqKey(e.target.value)}
                        disabled={isProcessing}
                        autoComplete="off"
                      />
                      <span className="input-icon">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                          <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
                          <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                          <line x1="12" y1="19" x2="12" y2="23" />
                          <line x1="8" y1="23" x2="16" y2="23" />
                        </svg>
                      </span>
                    </div>
                    <p className="config-hint">
                      🆓 Get a free Groq API key at <a href="https://console.groq.com" target="_blank" rel="noopener noreferrer">console.groq.com</a>
                    </p>
                  </div>
                )}

                {/* Model Selection */}
                <div className="config-field">
                  <label htmlFor="model-select">Model</label>
                  <div className="input-wrapper">
                    <select
                      id="model-select"
                      className="config-select"
                      value={model}
                      onChange={(e) => setModel(e.target.value)}
                      disabled={isProcessing}
                    >
                      {currentProvider.models.map((m) => (
                        <option key={m} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                    <span className="input-icon select-icon">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <polyline points="6 9 12 15 18 9" />
                      </svg>
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </section>
        )}

        {/* Upload Section */}
        <section className="section upload-section">
          <VideoUpload
            onFileSelect={handleFileSelect}
            disabled={isProcessing}
          />

          {selectedFile && status === 'idle' && (
            <button
              className="start-btn"
              onClick={handleStart}
              disabled={!apiKey.trim() || (provider === 'openrouter' && !groqKey.trim())}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <polygon points="5 3 19 12 5 21 5 3" />
              </svg>
              Start Processing
            </button>
          )}
        </section>

        {/* Progress Section */}
        {isProcessing && (
          <section className="section progress-section">
            <ProgressBar
              status={processingStatus}
              uploadProgress={uploadProgress}
              serverProgress={serverProgress}
            />
            <p className="progress-hint">
              {processingStatus === 'transcribing'
                ? '⏳ Transcription may take a few minutes for long videos...'
                : processingStatus === 'summarizing'
                ? '⏳ AI is generating your meeting recap...'
                : isReprocessing
                ? '⏳ Re-processing with new model...'
                : '⏳ Processing in progress...'}
            </p>
          </section>
        )}

        {/* Error Section */}
        {status === 'failed' && (
          <section className="section error-section">
            <div className="error-card">
              <div className="error-icon-wrap">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="12" cy="12" r="10" />
                  <line x1="15" y1="9" x2="9" y2="15" />
                  <line x1="9" y1="9" x2="15" y2="15" />
                </svg>
              </div>
              <h3>Processing Failed</h3>
              <p>{error}</p>
              <button className="retry-btn" onClick={handleReset}>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="23 4 23 10 17 10" />
                  <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
                </svg>
                Try Again
              </button>
            </div>
          </section>
        )}

        {/* Result Section */}
        {status === 'completed' && recap && (
          <section className="section result-section">
            <RecapDisplay
              recap={recap}
              recapTh={recapTh}
              recapEn={recapEn}
              transcript={transcript}
              fileId={fileId}
              onRecapUpdate={(updated) => {
                if (updated.recap) setRecap(updated.recap);
                if (updated.recapTh) setRecapTh(updated.recapTh);
                if (updated.recapEn) setRecapEn(updated.recapEn);
              }}
            />
            <DownloadButtons fileId={fileId} />

            {/* Re-process with different model */}
            <div className="reprocess-section">
              {!showReprocessConfig ? (
                <button
                  className="reprocess-btn"
                  onClick={() => setShowReprocessConfig(true)}
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <polyline points="23 4 23 10 17 10" />
                    <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
                  </svg>
                  🔄 Re-process with different model
                </button>
              ) : (
                <div className="reprocess-config">
                  <h4>🔄 Re-process with different model</h4>
                  <p className="reprocess-hint">Change the model above and click re-process. This will re-summarize using the existing transcript.</p>
                  <div className="reprocess-actions">
                    <button
                      className="reprocess-go-btn"
                      onClick={handleReprocess}
                      disabled={!apiKey.trim() || (provider === 'openrouter' && !groqKey.trim())}
                    >
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                        <polyline points="23 4 23 10 17 10" />
                        <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10" />
                      </svg>
                      Start Re-processing
                    </button>
                    <button
                      className="reprocess-cancel-btn"
                      onClick={() => setShowReprocessConfig(false)}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>

            <button className="new-btn" onClick={handleReset}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="12" y1="5" x2="12" y2="19" />
                <line x1="5" y1="12" x2="19" y2="12" />
              </svg>
              Process Another Video
            </button>
          </section>
        )}
      </main>

      <footer className="app-footer">
        <p>Built with ❤️ using React + FastAPI + OpenAI/OpenRouter/Groq • Meeting Recap © 2026</p>
      </footer>
    </div>
  );
}

export default App;
