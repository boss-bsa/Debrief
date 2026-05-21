/**
 * API service for communicating with the Meeting Recap backend.
 */
import axios from 'axios';

const API_BASE = process.env.REACT_APP_API_URL || 'http://localhost:8000/api';

const api = axios.create({
  baseURL: API_BASE,
  timeout: 7200000, // 2 hours for large file uploads and long processing
});

/**
 * Upload a video file.
 * @param {File} file - The video file to upload (.mp4 or .mov)
 * @param {Function} onProgress - Callback for upload progress (0-100)
 * @returns {Promise<{file_id: string, filename: string, file_size: number}>}
 */
export async function uploadVideo(file, onProgress) {
  const formData = new FormData();
  formData.append('file', file);

  const response = await api.post('/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (event) => {
      if (event.total && onProgress) {
        const percent = Math.round((event.loaded * 100) / event.total);
        onProgress(percent);
      }
    },
  });

  return response.data;
}

/**
 * Start processing an uploaded video.
 * @param {string} fileId - The file_id returned from upload
 * @param {Object} config - API configuration
 * @param {string} config.apiKey - API key for the selected provider
 * @param {string} config.provider - "openai" or "openrouter"
 * @param {string} [config.model] - Model name (optional)
 * @param {string} [config.openaiKey] - OpenAI key for transcription when using OpenRouter (legacy)
 * @param {string} [config.groqKey] - Groq key for Whisper transcription when using OpenRouter (free, recommended)
 * @returns {Promise<{file_id: string, status: string}>}
 */
export async function processVideo(fileId, config) {
  const payload = {
    file_id: fileId,
    api_key: config.apiKey,
    provider: config.provider,
  };
  if (config.model) {
    payload.model = config.model;
  }
  if (config.openaiKey) {
    payload.openai_key = config.openaiKey;
  }
  if (config.groqKey) {
    payload.groq_key = config.groqKey;
  }

  const response = await api.post('/process', payload);
  return response.data;
}

/**
 * Get the processing result.
 * @param {string} fileId - The file_id to check
 * @returns {Promise<Object>} Result with status, recap, transcript, error
 */
export async function getResult(fileId) {
  const response = await api.get(`/result/${fileId}`);
  return response.data;
}

/**
 * Get the download URL for text format.
 * @param {string} fileId
 * @param {string} lang - Language: 'th', 'en', or 'both' (default)
 * @returns {string} Download URL
 */
export function getTextDownloadUrl(fileId, lang = 'both') {
  return `${API_BASE}/result/${fileId}/download/text?lang=${lang}`;
}

/**
 * Get the download URL for PDF format.
 * @param {string} fileId
 * @param {string} lang - Language: 'th', 'en', or 'both' (default)
 * @returns {string} Download URL
 */
export function getPdfDownloadUrl(fileId, lang = 'both') {
  return `${API_BASE}/result/${fileId}/download/pdf?lang=${lang}`;
}

/**
 * Update recap data for a given file_id.
 * @param {string} fileId
 * @param {Object} data - { recap_th: {...}, recap_en: {...} } (partial updates allowed)
 * @returns {Promise<Object>} Updated result
 */
export async function updateRecap(fileId, data) {
  const response = await api.put(`/result/${fileId}`, data);
  return response.data;
}

/**
 * Re-process a previously uploaded video with a different model.
 * @param {string} fileId - The file_id to re-process
 * @param {Object} config - API configuration
 * @param {string} config.apiKey - API key for the selected provider
 * @param {string} config.provider - "openai" or "openrouter"
 * @param {string} [config.model] - Model name (optional)
 * @param {string} [config.openaiKey] - OpenAI key for transcription when using OpenRouter (legacy)
 * @param {string} [config.groqKey] - Groq key for Whisper transcription when using OpenRouter (free, recommended)
 * @param {boolean} [config.reTranscribe] - Whether to re-transcribe audio (default: false)
 * @returns {Promise<{file_id: string, status: string}>}
 */
export async function reprocessVideo(fileId, config) {
  const payload = {
    api_key: config.apiKey,
    provider: config.provider,
  };
  if (config.model) {
    payload.model = config.model;
  }
  if (config.openaiKey) {
    payload.openai_key = config.openaiKey;
  }
  if (config.groqKey) {
    payload.groq_key = config.groqKey;
  }
  if (config.reTranscribe) {
    payload.re_transcribe = true;
  }

  const response = await api.post(`/reprocess/${fileId}`, payload);
  return response.data;
}

/**
 * Poll for results until processing is complete.
 * @param {string} fileId
 * @param {Function} onStatusChange - Callback with current status
 * @param {Function} [onProgressChange] - Callback with current progress (0-100 within step)
 * @param {number} intervalMs - Polling interval in ms
 * @returns {Promise<Object>} Final result
 */
export async function pollForResult(fileId, onStatusChange, onProgressChange, intervalMs = 3000) {
  return new Promise((resolve, reject) => {
    const poll = async () => {
      try {
        const result = await getResult(fileId);
        if (onStatusChange) onStatusChange(result.status);
        if (onProgressChange && result.progress !== undefined && result.progress !== null) {
          onProgressChange(result.progress);
        }

        if (result.status === 'completed') {
          resolve(result);
          return;
        }

        if (result.status === 'failed') {
          reject(new Error(result.error || 'Processing failed'));
          return;
        }

        // Continue polling
        setTimeout(poll, intervalMs);
      } catch (error) {
        if (error.response && error.response.status === 404) {
          // Result not ready yet, keep polling
          setTimeout(poll, intervalMs);
        } else {
          reject(error);
        }
      }
    };

    poll();
  });
}

export default api;
