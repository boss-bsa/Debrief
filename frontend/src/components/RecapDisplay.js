import React, { useState, useCallback } from 'react';
import { updateRecap } from '../api';

function RecapDisplay({ recap, recapTh, recapEn, transcript, fileId, onRecapUpdate }) {
  const [showTranscript, setShowTranscript] = useState(false);
  const [copied, setCopied] = useState(false);
  const [activeLang, setActiveLang] = useState('th');
  const [isEditing, setIsEditing] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saveSuccess, setSaveSuccess] = useState(false);

  // Editable state: deep copies of recap data
  const [editRecapTh, setEditRecapTh] = useState(null);
  const [editRecapEn, setEditRecapEn] = useState(null);

  if (!recap) return null;

  // Determine which recap to show based on active language
  const hasTh = !!(recapTh || recap);
  const hasEn = !!recapEn;
  const activeRecap = activeLang === 'en' ? (recapEn || recap) : (recapTh || recap);
  const editRecap = activeLang === 'en' ? editRecapEn : editRecapTh;

  const handleCopy = async () => {
    const text = formatRecapPlainText(activeRecap, activeLang);
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      const textarea = document.createElement('textarea');
      textarea.value = text;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      document.body.removeChild(textarea);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleEditToggle = () => {
    if (isEditing) {
      // Cancel editing — discard changes
      setIsEditing(false);
      setEditRecapTh(null);
      setEditRecapEn(null);
      setSaveError('');
    } else {
      // Start editing — deep copy current data
      setEditRecapTh(JSON.parse(JSON.stringify(recapTh || recap || {})));
      setEditRecapEn(recapEn ? JSON.parse(JSON.stringify(recapEn)) : null);
      setIsEditing(true);
      setSaveError('');
      setSaveSuccess(false);
    }
  };

  const handleSave = async () => {
    if (!fileId) {
      setSaveError('No file ID available for saving');
      return;
    }

    setIsSaving(true);
    setSaveError('');
    setSaveSuccess(false);

    try {
      const payload = {};
      if (editRecapTh !== null) payload.recap_th = editRecapTh;
      if (editRecapEn !== null) payload.recap_en = editRecapEn;

      const result = await updateRecap(fileId, payload);

      // Notify parent of updated data
      if (onRecapUpdate) {
        onRecapUpdate({
          recap: result.recap,
          recapTh: result.recap_th,
          recapEn: result.recap_en,
        });
      }

      setIsEditing(false);
      setEditRecapTh(null);
      setEditRecapEn(null);
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 3000);
    } catch (err) {
      setSaveError(err.response?.data?.detail || err.message || 'Failed to save changes');
    } finally {
      setIsSaving(false);
    }
  };

  // Helper to update a field in the current edit recap
  const updateField = (field, value) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      return { ...prev, [field]: value };
    });
  };

  // Helper to update a list item
  const updateListItem = (field, index, value) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev[field] || [])];
      newList[index] = value;
      return { ...prev, [field]: newList };
    });
  };

  // Helper to add a list item
  const addListItem = (field, defaultValue = '') => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev[field] || []), defaultValue];
      return { ...prev, [field]: newList };
    });
  };

  // Helper to remove a list item
  const removeListItem = (field, index) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev[field] || [])];
      newList.splice(index, 1);
      return { ...prev, [field]: newList };
    });
  };

  // Helper to update action item
  const updateActionItem = (index, key, value) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.action_items || [])];
      newList[index] = { ...newList[index], [key]: value };
      return { ...prev, action_items: newList };
    });
  };

  // Helper to add action item
  const addActionItem = () => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.action_items || []), { owner: '', task: '', due_date: '' }];
      return { ...prev, action_items: newList };
    });
  };

  // Helper to remove action item
  const removeActionItem = (index) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.action_items || [])];
      newList.splice(index, 1);
      return { ...prev, action_items: newList };
    });
  };

  // Helper to update next meeting field
  const updateNextMeeting = (key, value) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      return { ...prev, next_meeting: { ...(prev.next_meeting || {}), [key]: value } };
    });
  };

  // Helper to update a discussion point field
  const updateDiscussionPoint = (index, key, value) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.discussion_detail || [])];
      newList[index] = { ...newList[index], [key]: value };
      return { ...prev, discussion_detail: newList };
    });
  };

  // Helper to add a discussion point
  const addDiscussionPoint = () => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.discussion_detail || []), { topic: '', detail: '', speaker: '', supporting_points: [] }];
      return { ...prev, discussion_detail: newList };
    });
  };

  // Helper to remove a discussion point
  const removeDiscussionPoint = (index) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.discussion_detail || [])];
      newList.splice(index, 1);
      return { ...prev, discussion_detail: newList };
    });
  };

  // Helper to update a supporting point within a discussion point
  const updateSupportingPoint = (dpIndex, spIndex, value) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.discussion_detail || [])];
      const newSp = [...(newList[dpIndex].supporting_points || [])];
      newSp[spIndex] = value;
      newList[dpIndex] = { ...newList[dpIndex], supporting_points: newSp };
      return { ...prev, discussion_detail: newList };
    });
  };

  // Helper to add a supporting point within a discussion point
  const addSupportingPoint = (dpIndex) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.discussion_detail || [])];
      const newSp = [...(newList[dpIndex].supporting_points || []), ''];
      newList[dpIndex] = { ...newList[dpIndex], supporting_points: newSp };
      return { ...prev, discussion_detail: newList };
    });
  };

  // Helper to remove a supporting point within a discussion point
  const removeSupportingPoint = (dpIndex, spIndex) => {
    const setter = activeLang === 'en' ? setEditRecapEn : setEditRecapTh;
    setter(prev => {
      if (prev === null) return null;
      const newList = [...(prev.discussion_detail || [])];
      const newSp = [...(newList[dpIndex].supporting_points || [])];
      newSp.splice(spIndex, 1);
      newList[dpIndex] = { ...newList[dpIndex], supporting_points: newSp };
      return { ...prev, discussion_detail: newList };
    });
  };

  // Helper to check if next_meeting has any data
  const hasNextMeeting = activeRecap.next_meeting && (
    activeRecap.next_meeting.date || activeRecap.next_meeting.time ||
    activeRecap.next_meeting.location || activeRecap.next_meeting.agenda
  );

  // Render editable text field
  const renderEditableText = (value, onChange, placeholder = '', multiline = false) => {
    if (!isEditing) return <span>{value || 'N/A'}</span>;
    if (multiline) {
      return (
        <textarea
          className="edit-textarea"
          value={value || ''}
          onChange={e => onChange(e.target.value)}
          placeholder={placeholder}
          rows={3}
        />
      );
    }
    return (
      <input
        className="edit-input"
        type="text"
        value={value || ''}
        onChange={e => onChange(e.target.value)}
        placeholder={placeholder}
      />
    );
  };

  // Render editable list
  const renderEditableList = (items, field, isOrdered = false) => {
    if (!isEditing) {
      const Tag = isOrdered ? 'ol' : 'ul';
      const className = isOrdered ? 'agenda-list' : '';
      return (
        <Tag className={className}>
          {(items || []).map((item, idx) => (
            <li key={idx}>{item}</li>
          ))}
        </Tag>
      );
    }

    return (
      <div className="edit-list">
        {(items || []).map((item, idx) => (
          <div key={idx} className="edit-list-item">
            {!isOrdered && <span className="edit-bullet">•</span>}
            {isOrdered && <span className="edit-number">{idx + 1}.</span>}
            <input
              className="edit-input edit-list-input"
              type="text"
              value={item}
              onChange={e => updateListItem(field, idx, e.target.value)}
            />
            <button
              className="edit-remove-btn"
              onClick={() => removeListItem(field, idx)}
              title="Remove item"
            >
              ✕
            </button>
          </div>
        ))}
        <button className="edit-add-btn" onClick={() => addListItem(field)}>
          + Add item
        </button>
      </div>
    );
  };

  // Data source for rendering
  const data = isEditing ? editRecap : activeRecap;

  return (
    <div className={`recap-container ${isEditing ? 'editing' : ''}`}>
      <div className="recap-header">
        <h2>📋 Meeting Recap</h2>
        <div className="recap-header-actions">
          {saveSuccess && <span className="save-success">✅ Saved!</span>}
          <button className="copy-btn" onClick={handleCopy}>
            {copied ? '✅ Copied!' : '📋 Copy'}
          </button>
          {fileId && (
            <button
              className={`edit-toggle-btn ${isEditing ? 'active' : ''}`}
              onClick={handleEditToggle}
              disabled={isSaving}
            >
              {isEditing ? '✕ Cancel' : '✏️ Edit'}
            </button>
          )}
        </div>
      </div>

      {/* Save bar when editing */}
      {isEditing && (
        <div className="edit-save-bar">
          <div className="edit-save-info">
            <span className="edit-mode-label">✏️ Edit Mode — {activeLang === 'en' ? 'English' : 'ภาษาไทย'}</span>
            {saveError && <span className="save-error">{saveError}</span>}
          </div>
          <button
            className="save-btn"
            onClick={handleSave}
            disabled={isSaving}
          >
            {isSaving ? '⏳ Saving...' : '💾 Save Changes'}
          </button>
        </div>
      )}

      {/* Language Toggle */}
      <div className="lang-toggle-container">
        <div className="lang-toggle">
          <button
            className={`lang-btn ${activeLang === 'th' ? 'active' : ''}`}
            onClick={() => setActiveLang('th')}
            disabled={!hasTh}
          >
            🇹🇭 ภาษาไทย
          </button>
          <button
            className={`lang-btn ${activeLang === 'en' ? 'active' : ''}`}
            onClick={() => setActiveLang('en')}
            disabled={!hasEn}
          >
            🇬🇧 English
          </button>
        </div>
        {!hasEn && (
          <p className="lang-hint">English recap not available</p>
        )}
      </div>

      {/* Meeting Title */}
      {data.meeting_title && (
        <section className="recap-section title-section">
          <h3>{activeLang === 'en' ? '📌 Meeting Title' : '📌 ชื่อการประชุม'}</h3>
          <p className="meeting-title-text">
            {renderEditableText(
              data.meeting_title,
              v => updateField('meeting_title', v),
              'Meeting title...'
            )}
          </p>
        </section>
      )}

      {/* Objective */}
      <section className="recap-section objective-section">
        <h3>{activeLang === 'en' ? '🎯 Objective' : '🎯 จุดประสงค์'}</h3>
        <p>
          {renderEditableText(
            data.objective,
            v => updateField('objective', v),
            'Objective...',
            true
          )}
        </p>
      </section>

      {/* Attendees */}
      {(isEditing || (data.attendees && data.attendees.length > 0)) && (
        <section className="recap-section attendees-section">
          <h3>{activeLang === 'en' ? '👥 Attendees' : '👥 ผู้เข้าร่วม'}</h3>
          {isEditing ? (
            <div className="edit-list">
              {(data.attendees || []).map((item, idx) => (
                <div key={idx} className="edit-list-item">
                  <span className="edit-bullet">•</span>
                  <input
                    className="edit-input edit-list-input"
                    type="text"
                    value={item}
                    onChange={e => updateListItem('attendees', idx, e.target.value)}
                    placeholder="Attendee name..."
                  />
                  <button className="edit-remove-btn" onClick={() => removeListItem('attendees', idx)} title="Remove">✕</button>
                </div>
              ))}
              <button className="edit-add-btn" onClick={() => addListItem('attendees')}>+ Add attendee</button>
            </div>
          ) : (
            <div className="attendees-list">
              {data.attendees.map((item, idx) => (
                <span key={idx} className="attendee-badge">{item}</span>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Agenda */}
      {(isEditing || (data.agenda && data.agenda.length > 0)) && (
        <section className="recap-section agenda-section">
          <h3>{activeLang === 'en' ? '📝 Agenda' : '📝 วาระการประชุม'}</h3>
          {renderEditableList(data.agenda, 'agenda', true)}
        </section>
      )}

      {/* Key Discussion */}
      <section className="recap-section discussion-section">
        <h3>{activeLang === 'en' ? '💬 Key Discussion' : '💬 ประเด็นสนทนาสำคัญ'}</h3>
        {renderEditableList(data.key_discussion, 'key_discussion')}
      </section>

      {/* Discussion Detail */}
      {(isEditing || (data.discussion_detail && data.discussion_detail.length > 0)) && (
        <section className="recap-section discussion-detail-section">
          <h3>{activeLang === 'en' ? '🔍 Discussion Detail' : '🔍 รายละเอียดประเด็นสนทนา'}</h3>
          {isEditing ? (
            <div className="edit-discussion-detail">
              {(data.discussion_detail || []).map((item, idx) => (
                <div key={idx} className="edit-discussion-point-card">
                  <div className="edit-action-item-row">
                    <label>{activeLang === 'en' ? 'Topic:' : 'หัวข้อ:'}</label>
                    <input
                      className="edit-input"
                      type="text"
                      value={item.topic || ''}
                      onChange={e => updateDiscussionPoint(idx, 'topic', e.target.value)}
                      placeholder="Topic..."
                    />
                  </div>
                  <div className="edit-action-item-row">
                    <label>{activeLang === 'en' ? 'Detail:' : 'รายละเอียด:'}</label>
                    <textarea
                      className="edit-textarea"
                      value={item.detail || ''}
                      onChange={e => updateDiscussionPoint(idx, 'detail', e.target.value)}
                      placeholder="Detail..."
                      rows={3}
                    />
                  </div>
                  <div className="edit-action-item-row">
                    <label>{activeLang === 'en' ? 'Speaker:' : 'ผู้พูด:'}</label>
                    <input
                      className="edit-input"
                      type="text"
                      value={item.speaker || ''}
                      onChange={e => updateDiscussionPoint(idx, 'speaker', e.target.value)}
                      placeholder="Speaker..."
                    />
                  </div>
                  <div className="edit-list">
                    <label>{activeLang === 'en' ? 'Supporting Points:' : 'ข้อความสนับสนุน:'}</label>
                    {(item.supporting_points || []).map((sp, spIdx) => (
                      <div key={spIdx} className="edit-list-item">
                        <span className="edit-bullet">→</span>
                        <input
                          className="edit-input edit-list-input"
                          type="text"
                          value={sp}
                          onChange={e => updateSupportingPoint(idx, spIdx, e.target.value)}
                        />
                        <button
                          className="edit-remove-btn"
                          onClick={() => removeSupportingPoint(idx, spIdx)}
                          title="Remove"
                        >
                          ✕
                        </button>
                      </div>
                    ))}
                    <button className="edit-add-btn" onClick={() => addSupportingPoint(idx)}>
                      + {activeLang === 'en' ? 'Add supporting point' : 'เพิ่มข้อความสนับสนุน'}
                    </button>
                  </div>
                  <button className="edit-remove-btn action-remove" onClick={() => removeDiscussionPoint(idx)} title="Remove">
                    ✕ {activeLang === 'en' ? 'Remove' : 'ลบ'}
                  </button>
                </div>
              ))}
              <button className="edit-add-btn" onClick={addDiscussionPoint}>
                + {activeLang === 'en' ? 'Add discussion point' : 'เพิ่มประเด็นสนทนา'}
              </button>
            </div>
          ) : (
            <div className="discussion-detail-grid">
              {(data.discussion_detail || []).map((item, idx) => (
                <div key={idx} className="discussion-point-card">
                  <div className="discussion-point-topic">
                    <span className="topic-badge">📌 {item.topic || 'N/A'}</span>
                    {item.speaker && <span className="speaker-badge">👤 {item.speaker}</span>}
                  </div>
                  {item.detail && <div className="discussion-point-detail">{item.detail}</div>}
                  {item.supporting_points && item.supporting_points.length > 0 && (
                    <div className="discussion-point-supporting">
                      {(item.supporting_points || []).map((sp, spIdx) => (
                        <div key={spIdx} className="supporting-point">
                          <span className="supporting-arrow">→</span> {sp}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Decisions */}
      <section className="recap-section decisions-section">
        <h3>{activeLang === 'en' ? '✅ Decisions' : '✅ ข้อตัดสินใจ'}</h3>
        {renderEditableList(data.decisions, 'decisions')}
      </section>

      {/* Action Items */}
      <section className="recap-section actions-section">
        <h3>{activeLang === 'en' ? '🎯 Action Items' : '🎯 สิ่งที่ต้องทำ'}</h3>
        {isEditing ? (
          <div className="edit-action-items">
            {(data.action_items || []).map((item, idx) => (
              <div key={idx} className="edit-action-item-card">
                <div className="edit-action-item-row">
                  <label>{activeLang === 'en' ? 'Owner:' : 'ผู้รับผิดชอบ:'}</label>
                  <input
                    className="edit-input"
                    type="text"
                    value={item.owner || ''}
                    onChange={e => updateActionItem(idx, 'owner', e.target.value)}
                    placeholder="Owner..."
                  />
                </div>
                <div className="edit-action-item-row">
                  <label>{activeLang === 'en' ? 'Task:' : 'งาน:'}</label>
                  <input
                    className="edit-input"
                    type="text"
                    value={item.task || ''}
                    onChange={e => updateActionItem(idx, 'task', e.target.value)}
                    placeholder="Task..."
                  />
                </div>
                <div className="edit-action-item-row">
                  <label>{activeLang === 'en' ? 'Due:' : 'กำหนด:'}</label>
                  <input
                    className="edit-input"
                    type="text"
                    value={item.due_date || ''}
                    onChange={e => updateActionItem(idx, 'due_date', e.target.value)}
                    placeholder="Due date..."
                  />
                </div>
                <button className="edit-remove-btn action-remove" onClick={() => removeActionItem(idx)} title="Remove">✕ Remove</button>
              </div>
            ))}
            <button className="edit-add-btn" onClick={addActionItem}>+ Add action item</button>
          </div>
        ) : (
          <div className="action-items-grid">
            {(data.action_items || []).map((item, idx) => (
              <div key={idx} className="action-item-card">
                <div className="action-owner">
                  <span className="owner-badge">{item.owner || 'TBD'}</span>
                </div>
                <div className="action-task">{item.task || ''}</div>
                <div className="action-due">
                  <span className="due-label">{activeLang === 'en' ? 'Due:' : 'กำหนด:'}</span>{' '}
                  <span className="due-date">{item.due_date || 'TBD'}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Open Issues */}
      <section className="recap-section issues-section">
        <h3>{activeLang === 'en' ? '❓ Open Issues' : '❓ ประเด็นที่ยังไม่ได้ข้อสรุป'}</h3>
        {renderEditableList(data.open_issues, 'open_issues')}
      </section>

      {/* Next Meeting */}
      {(isEditing || hasNextMeeting) && (
        <section className="recap-section next-meeting-section">
          <h3>{activeLang === 'en' ? '📅 Next Meeting' : '📅 การประชุมครั้งถัดไป'}</h3>
          {isEditing ? (
            <div className="edit-next-meeting">
              <div className="edit-action-item-row">
                <label>{activeLang === 'en' ? 'Date:' : 'วันที่:'}</label>
                <input
                  className="edit-input"
                  type="text"
                  value={data.next_meeting?.date || ''}
                  onChange={e => updateNextMeeting('date', e.target.value)}
                  placeholder="Date..."
                />
              </div>
              <div className="edit-action-item-row">
                <label>{activeLang === 'en' ? 'Time:' : 'เวลา:'}</label>
                <input
                  className="edit-input"
                  type="text"
                  value={data.next_meeting?.time || ''}
                  onChange={e => updateNextMeeting('time', e.target.value)}
                  placeholder="Time..."
                />
              </div>
              <div className="edit-action-item-row">
                <label>{activeLang === 'en' ? 'Location:' : 'สถานที่:'}</label>
                <input
                  className="edit-input"
                  type="text"
                  value={data.next_meeting?.location || ''}
                  onChange={e => updateNextMeeting('location', e.target.value)}
                  placeholder="Location..."
                />
              </div>
              <div className="edit-action-item-row">
                <label>{activeLang === 'en' ? 'Agenda:' : 'วาระ:'}</label>
                <input
                  className="edit-input"
                  type="text"
                  value={data.next_meeting?.agenda || ''}
                  onChange={e => updateNextMeeting('agenda', e.target.value)}
                  placeholder="Agenda..."
                />
              </div>
            </div>
          ) : hasNextMeeting ? (
            <div className="next-meeting-card">
              {activeRecap.next_meeting.date && (
                <div className="next-meeting-row">
                  <span className="next-meeting-label">{activeLang === 'en' ? 'Date:' : 'วันที่:'}</span>
                  <span className="next-meeting-value">{activeRecap.next_meeting.date}</span>
                </div>
              )}
              {activeRecap.next_meeting.time && (
                <div className="next-meeting-row">
                  <span className="next-meeting-label">{activeLang === 'en' ? 'Time:' : 'เวลา:'}</span>
                  <span className="next-meeting-value">{activeRecap.next_meeting.time}</span>
                </div>
              )}
              {activeRecap.next_meeting.location && (
                <div className="next-meeting-row">
                  <span className="next-meeting-label">{activeLang === 'en' ? 'Location:' : 'สถานที่:'}</span>
                  <span className="next-meeting-value">{activeRecap.next_meeting.location}</span>
                </div>
              )}
              {activeRecap.next_meeting.agenda && (
                <div className="next-meeting-row">
                  <span className="next-meeting-label">{activeLang === 'en' ? 'Agenda:' : 'วาระ:'}</span>
                  <span className="next-meeting-value">{activeRecap.next_meeting.agenda}</span>
                </div>
              )}
            </div>
          ) : null}
        </section>
      )}

      {/* References */}
      {(isEditing || (data.references && data.references.length > 0)) && (
        <section className="recap-section references-section">
          <h3>{activeLang === 'en' ? '📎 References' : '📎 เอกสารอ้างอิง'}</h3>
          {renderEditableList(data.references, 'references')}
        </section>
      )}

      {/* Transcript toggle */}
      {transcript && (
        <div className="transcript-section">
          <button
            className="transcript-toggle"
            onClick={() => setShowTranscript(!showTranscript)}
          >
            {showTranscript ? '🔽 Hide' : '▶️ Show'} Full Transcript
          </button>
          {showTranscript && (
            <div className="transcript-content">
              <pre>{transcript}</pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function formatRecapPlainText(recap, lang = 'th') {
  const lines = [];

  if (lang === 'en') {
    lines.push('=== MEETING RECAP (English) ===');
    lines.push('');

    if (recap.meeting_title) {
      lines.push('MEETING TITLE:');
      lines.push(recap.meeting_title);
      lines.push('');
    }

    lines.push('OBJECTIVE:');
    lines.push(recap.objective || 'N/A');
    lines.push('');

    if (recap.attendees && recap.attendees.length > 0) {
      lines.push('ATTENDEES:');
      recap.attendees.forEach((item) => lines.push(`  • ${item}`));
      lines.push('');
    }

    if (recap.agenda && recap.agenda.length > 0) {
      lines.push('AGENDA:');
      recap.agenda.forEach((item, idx) => lines.push(`  ${idx + 1}. ${item}`));
      lines.push('');
    }

    lines.push('KEY DISCUSSION:');
    (recap.key_discussion || []).forEach((item) => lines.push(`  • ${item}`));
    lines.push('');

    if (recap.discussion_detail && recap.discussion_detail.length > 0) {
      lines.push('DISCUSSION DETAIL:');
      recap.discussion_detail.forEach((item) => {
        if (item.topic) lines.push(`  📌 Topic: ${item.topic}`);
        if (item.speaker) lines.push(`     Speaker: ${item.speaker}`);
        if (item.detail) lines.push(`     Detail: ${item.detail}`);
        (item.supporting_points || []).forEach((sp) => lines.push(`     → ${sp}`));
        lines.push('');
      });
    }

    lines.push('DECISIONS:');
    (recap.decisions || []).forEach((item) => lines.push(`  • ${item}`));
    lines.push('');

    lines.push('ACTION ITEMS:');
    (recap.action_items || []).forEach((item) => {
      lines.push(`  • [${item.owner || 'TBD'}] - ${item.task || ''} - Due: ${item.due_date || 'TBD'}`);
    });
    lines.push('');

    lines.push('OPEN ISSUES:');
    (recap.open_issues || []).forEach((item) => lines.push(`  • ${item}`));
    lines.push('');

    if (recap.next_meeting && (recap.next_meeting.date || recap.next_meeting.time || recap.next_meeting.location || recap.next_meeting.agenda)) {
      lines.push('NEXT MEETING:');
      if (recap.next_meeting.date) lines.push(`  Date: ${recap.next_meeting.date}`);
      if (recap.next_meeting.time) lines.push(`  Time: ${recap.next_meeting.time}`);
      if (recap.next_meeting.location) lines.push(`  Location: ${recap.next_meeting.location}`);
      if (recap.next_meeting.agenda) lines.push(`  Agenda: ${recap.next_meeting.agenda}`);
      lines.push('');
    }

    if (recap.references && recap.references.length > 0) {
      lines.push('REFERENCES:');
      recap.references.forEach((item) => lines.push(`  • ${item}`));
    }
  } else {
    lines.push('=== สรุปการประชุม (ภาษาไทย) ===');
    lines.push('');

    if (recap.meeting_title) {
      lines.push('ชื่อการประชุม:');
      lines.push(recap.meeting_title);
      lines.push('');
    }

    lines.push('จุดประสงค์:');
    lines.push(recap.objective || 'N/A');
    lines.push('');

    if (recap.attendees && recap.attendees.length > 0) {
      lines.push('ผู้เข้าร่วม:');
      recap.attendees.forEach((item) => lines.push(`  • ${item}`));
      lines.push('');
    }

    if (recap.agenda && recap.agenda.length > 0) {
      lines.push('วาระการประชุม:');
      recap.agenda.forEach((item, idx) => lines.push(`  ${idx + 1}. ${item}`));
      lines.push('');
    }

    lines.push('ประเด็นสนทนาสำคัญ:');
    (recap.key_discussion || []).forEach((item) => lines.push(`  • ${item}`));
    lines.push('');

    if (recap.discussion_detail && recap.discussion_detail.length > 0) {
      lines.push('รายละเอียดประเด็นสนทนา:');
      recap.discussion_detail.forEach((item) => {
        if (item.topic) lines.push(`  📌 หัวข้อ: ${item.topic}`);
        if (item.speaker) lines.push(`     ผู้พูด: ${item.speaker}`);
        if (item.detail) lines.push(`     รายละเอียด: ${item.detail}`);
        (item.supporting_points || []).forEach((sp) => lines.push(`     → ${sp}`));
        lines.push('');
      });
    }

    lines.push('ข้อตัดสินใจ:');
    (recap.decisions || []).forEach((item) => lines.push(`  • ${item}`));
    lines.push('');

    lines.push('สิ่งที่ต้องทำ:');
    (recap.action_items || []).forEach((item) => {
      lines.push(`  • [${item.owner || 'TBD'}] - ${item.task || ''} - กำหนด: ${item.due_date || 'TBD'}`);
    });
    lines.push('');

    lines.push('ประเด็นที่ยังไม่ได้ข้อสรุป:');
    (recap.open_issues || []).forEach((item) => lines.push(`  • ${item}`));
    lines.push('');

    if (recap.next_meeting && (recap.next_meeting.date || recap.next_meeting.time || recap.next_meeting.location || recap.next_meeting.agenda)) {
      lines.push('การประชุมครั้งถัดไป:');
      if (recap.next_meeting.date) lines.push(`  วันที่: ${recap.next_meeting.date}`);
      if (recap.next_meeting.time) lines.push(`  เวลา: ${recap.next_meeting.time}`);
      if (recap.next_meeting.location) lines.push(`  สถานที่: ${recap.next_meeting.location}`);
      if (recap.next_meeting.agenda) lines.push(`  วาระ: ${recap.next_meeting.agenda}`);
      lines.push('');
    }

    if (recap.references && recap.references.length > 0) {
      lines.push('เอกสารอ้างอิง:');
      recap.references.forEach((item) => lines.push(`  • ${item}`));
    }
  }

  return lines.join('\n');
}

export default RecapDisplay;
