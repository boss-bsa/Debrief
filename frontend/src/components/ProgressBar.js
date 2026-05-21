import React, { useState, useEffect, useRef } from 'react';

const STATUS_CONFIG = {
  uploaded: { label: 'Uploaded', icon: '📤' },
  extracting_audio: { label: 'Extracting Audio', icon: '🎵' },
  transcribing: { label: 'Transcribing Speech', icon: '📝' },
  summarizing: { label: 'AI Summarizing', icon: '🤖' },
  completed: { label: 'Complete!', icon: '✅' },
  failed: { label: 'Failed', icon: '❌' },
};

// Each status step has a start and end percentage range
const STATUS_RANGES = {
  uploaded:          { start: 0,   end: 10 },
  extracting_audio:  { start: 10,  end: 30 },
  transcribing:      { start: 30,  end: 65 },
  summarizing:       { start: 65,  end: 90 },
  completed:         { start: 100, end: 100 },
  failed:            { start: 0,   end: 0 },
};

function ProgressBar({ status, uploadProgress, error, serverProgress }) {
  const [displayPercent, setDisplayPercent] = useState(0);
  const [statusEntryTime, setStatusEntryTime] = useState(Date.now());
  const prevStatusRef = useRef(status);

  // When status changes, reset the timer and jump to the new range start
  useEffect(() => {
    if (status !== prevStatusRef.current) {
      prevStatusRef.current = status;
      setStatusEntryTime(Date.now());
      const range = STATUS_RANGES[status];
      if (range) {
        setDisplayPercent(range.start);
      }
    }
  }, [status]);

  // Animate progress within the current status range
  useEffect(() => {
    if (status === 'completed') {
      setDisplayPercent(100);
      return;
    }
    if (status === 'failed') {
      setDisplayPercent(0);
      return;
    }

    const range = STATUS_RANGES[status];
    if (!range) return;

    // If server provides real progress, use it directly
    if (serverProgress !== undefined && serverProgress !== null && serverProgress > 0) {
      // Map server progress (0-100) into the current status range
      const mapped = range.start + (serverProgress / 100) * (range.end - range.start);
      setDisplayPercent(Math.min(mapped, range.end));
      return;
    }

    // During upload phase, use actual upload progress
    if (status === 'uploaded' && uploadProgress !== undefined) {
      const mapped = range.start + (Math.min(uploadProgress, 100) / 100) * (range.end - range.start);
      setDisplayPercent(mapped);
      return;
    }

    // Simulated progress: animate from start to ~85% of range over time
    // Uses asymptotic approach so it never reaches the end until status changes
    const interval = setInterval(() => {
      const elapsed = (Date.now() - statusEntryTime) / 1000; // seconds
      // Asymptotic function: approaches 0.85 over ~60 seconds
      const progressRatio = 1 - Math.exp(-elapsed / 30);
      const targetPercent = range.start + progressRatio * (range.end - range.start) * 0.85;

      setDisplayPercent(prev => {
        // Only move forward, never backward
        return Math.max(prev, Math.min(targetPercent, range.end * 0.95));
      });
    }, 500);

    return () => clearInterval(interval);
  }, [status, uploadProgress, serverProgress, statusEntryTime]);

  const config = STATUS_CONFIG[status] || { label: status, icon: '⏳' };
  const roundedPercent = Math.round(displayPercent);

  return (
    <div className="progress-container">
      <div className="progress-header">
        <span className="progress-icon">{config.icon}</span>
        <span className="progress-label">{config.label}</span>
        <span className="progress-percent">{roundedPercent}%</span>
      </div>

      <div className="progress-bar-track">
        <div
          className={`progress-bar-fill ${status === 'failed' ? 'failed' : ''}`}
          style={{ width: `${roundedPercent}%` }}
        />
      </div>

      {/* Step indicators */}
      <div className="progress-steps">
        {['uploaded', 'extracting_audio', 'transcribing', 'summarizing', 'completed'].map((step, idx) => {
          const stepConfig = STATUS_CONFIG[step];
          const stepRange = STATUS_RANGES[step];
          const currentRange = STATUS_RANGES[status];
          const isActive = step === status;
          const isDone = currentRange && currentRange.start >= stepRange.end;
          const isFailed = status === 'failed';

          return (
            <div
              key={step}
              className={`progress-step ${isActive ? 'active' : ''} ${isDone ? 'done' : ''} ${isFailed ? 'failed' : ''}`}
            >
              <div className="step-dot">
                {isDone ? '✓' : idx + 1}
              </div>
              <span className="step-label">{stepConfig.label}</span>
            </div>
          );
        })}
      </div>

      {error && (
        <div className="progress-error">
          ⚠️ {error}
        </div>
      )}
    </div>
  );
}

export default ProgressBar;
