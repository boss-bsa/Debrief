import React, { useState } from 'react';
import { getTextDownloadUrl, getPdfDownloadUrl } from '../api';

function DownloadButtons({ fileId }) {
  const [downloadLang, setDownloadLang] = useState('both');

  if (!fileId) return null;

  return (
    <div className="download-buttons">
      <h3>📥 Download Recap</h3>
      
      {/* Language selector for downloads */}
      <div className="download-lang-selector">
        <label>Language / ภาษา:</label>
        <div className="download-lang-options">
          <button
            className={`download-lang-btn ${downloadLang === 'both' ? 'active' : ''}`}
            onClick={() => setDownloadLang('both')}
          >
            🌐 Both
          </button>
          <button
            className={`download-lang-btn ${downloadLang === 'th' ? 'active' : ''}`}
            onClick={() => setDownloadLang('th')}
          >
            🇹🇭 ไทย
          </button>
          <button
            className={`download-lang-btn ${downloadLang === 'en' ? 'active' : ''}`}
            onClick={() => setDownloadLang('en')}
          >
            🇬🇧 EN
          </button>
        </div>
      </div>

      <div className="download-options">
        <a
          href={getTextDownloadUrl(fileId, downloadLang)}
          download
          className="download-btn text-btn"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="16" y1="13" x2="8" y2="13" />
            <line x1="16" y1="17" x2="8" y2="17" />
            <polyline points="10 9 9 9 8 9" />
          </svg>
          Download as Text
        </a>
        <a
          href={getPdfDownloadUrl(fileId, downloadLang)}
          download
          className="download-btn pdf-btn"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
          </svg>
          Download as PDF
        </a>
      </div>
    </div>
  );
}

export default DownloadButtons;
