'use strict';

(function() {
  var CACHE = new Map();
  var MODAL_ID = 'waafirDocumentTranslateModal';
  var LANGUAGES = [
    { value: 'en', label: 'English' },
    { value: 'es', label: 'Spanish' },
    { value: 'fr', label: 'French' },
    { value: 'de', label: 'German' },
    { value: 'ar', label: 'Arabic' },
    { value: 'pt', label: 'Portuguese' },
    { value: 'zh', label: 'Chinese (Simplified)' },
    { value: 'ja', label: 'Japanese' },
    { value: 'uz', label: 'Uzbek' }
  ];

  var modalInstance = null;

  function getCacheKey(documentId, language, transactionId) {
    return String(documentId || '') + '|' + String(language || '') + '|' + String(transactionId || '');
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    var div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  function formatParagraphs(text) {
    if (!text) return '';
    return text
      .split(/\n{2,}/)
      .map(function(block) {
        var trimmed = block.trim();
        if (!trimmed.length) return '';
        return '<p>' + escapeHtml(trimmed).replace(/\n/g, '<br>') + '</p>';
      })
      .join('');
  }

  function ensureModal() {
    var modal = document.getElementById(MODAL_ID);
    if (!modal) {
      modal = document.createElement('div');
      modal.id = MODAL_ID;
      modal.className = 'modal fade waafir-document-translate-modal';
      modal.tabIndex = -1;
      modal.setAttribute('aria-hidden', 'true');
      modal.innerHTML =
        '<div class="modal-dialog modal-xl modal-dialog-centered modal-dialog-scrollable">' +
        '  <div class="modal-content">' +
        '    <div class="modal-header flex-wrap">' +
        '      <div class="flex-grow-1">' +
        '        <h5 class="modal-title waafir-document-translate-title">Translate Document</h5>' +
        '        <div class="waafir-document-translate-meta text-muted small"></div>' +
        '      </div>' +
        '      <div class="d-flex align-items-center gap-2 flex-wrap">' +
        '        <label class="form-label mb-0 small text-muted">Language</label>' +
        '        <select class="form-select form-select-sm" data-translate-language></select>' +
        '        <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>' +
        '      </div>' +
        '    </div>' +
        '    <div class="modal-body">' +
        '      <div class="waafir-document-translate-body">' +
        '        <div class="waafir-translate-loading">Preparing translation...</div>' +
        '      </div>' +
        '    </div>' +
        '  </div>' +
        '</div>';
      document.body.appendChild(modal);
    }

    var selectEl = modal.querySelector('[data-translate-language]');
    if (selectEl && !selectEl.dataset.optionsInit) {
      selectEl.innerHTML = LANGUAGES.map(function(lang) {
        return '<option value="' + lang.value + '">' + lang.label + '</option>';
      }).join('');
      selectEl.dataset.optionsInit = '1';
    }
    if (selectEl && !selectEl.dataset.bound) {
      selectEl.dataset.bound = '1';
      selectEl.addEventListener('change', function() {
        var docId = modal.dataset.documentId;
        if (!docId) return;
        var language = selectEl.value;
        var transactionId = modal.dataset.transactionId || null;
        requestTranslation(docId, language, transactionId);
      });
    }

    if (!modal.dataset.translateBound) {
      modal.dataset.translateBound = '1';
      modal.addEventListener('hidden.bs.modal', function() {
        modal.dataset.documentId = '';
        modal.dataset.transactionId = '';
      });
    }

    return {
      modal: modal,
      titleEl: modal.querySelector('.waafir-document-translate-title'),
      metaEl: modal.querySelector('.waafir-document-translate-meta'),
      bodyEl: modal.querySelector('.waafir-document-translate-body'),
      selectEl: selectEl
    };
  }

  function showModal(documentName) {
    var elements = ensureModal();
    if (elements.titleEl) {
      elements.titleEl.textContent = documentName ? 'Translate: ' + documentName : 'Translate Document';
    }
    if (elements.metaEl) {
      elements.metaEl.textContent = '';
    }
    setModalLoading(elements.bodyEl);

    if (window.bootstrap && window.bootstrap.Modal) {
      modalInstance = window.bootstrap.Modal.getOrCreateInstance(elements.modal, {
        keyboard: true,
        backdrop: 'static'
      });
      modalInstance.show();
    } else {
      elements.modal.classList.add('show');
      elements.modal.style.display = 'block';
      elements.modal.removeAttribute('aria-hidden');
    }

    return elements;
  }

  function setModalLoading(bodyEl) {
    if (!bodyEl) return;
    bodyEl.innerHTML = '<div class="waafir-translate-loading">Translating document...</div>';
  }

  function setModalContent(bodyEl, text) {
    if (!bodyEl) return;
    bodyEl.innerHTML = formatParagraphs(text);
  }

  function setModalError(bodyEl, message) {
    if (!bodyEl) return;
    bodyEl.innerHTML = '<div class="waafir-translate-error text-danger">' + escapeHtml(message || 'Translation unavailable.') + '</div>';
  }

  function getCsrfToken() {
    var match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function requestTranslation(documentId, language, transactionId) {
    var elements = ensureModal();
    var bodyEl = elements.bodyEl;
    var cacheKey = getCacheKey(documentId, language, transactionId);

    elements.modal.dataset.documentId = documentId;
    elements.modal.dataset.transactionId = transactionId || '';
    elements.modal.dataset.language = language;

    if (elements.selectEl && elements.selectEl.value !== language) {
      elements.selectEl.value = language;
    }

    if (CACHE.has(cacheKey)) {
      setModalContent(bodyEl, CACHE.get(cacheKey));
      return;
    }

    setModalLoading(bodyEl);

    return fetch('/api/documents/' + documentId + '/translate/', {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getCsrfToken(),
        'X-Requested-With': 'XMLHttpRequest'
      },
      body: JSON.stringify({
        language: language,
        transaction_id: transactionId || null
      })
    })
      .then(function(response) {
        if (!response.ok) {
          // Try to extract error message from response
          return response.json().then(function(errorData) {
            var errorMessage = errorData.error || 'This file does not contain extractable text data. Translation is only available for text-based documents.';
            var error = new Error(errorMessage);
            error.response = response;
            error.errorData = errorData;
            throw error;
          }).catch(function(parseErr) {
            // If JSON parsing fails, try to get text response
            return response.text().then(function(text) {
              var errorMessage = text || 'This file does not contain extractable text data. Translation is only available for text-based documents.';
              var error = new Error(errorMessage);
              error.response = response;
              throw error;
            }).catch(function() {
              // Final fallback
              var error = new Error('This file does not contain extractable text data. Translation is only available for text-based documents.');
              error.response = response;
              throw error;
            });
          });
        }
        return response.json();
      })
      .then(function(json) {
        CACHE.set(cacheKey, json.translation || '');
        setModalContent(bodyEl, json.translation || '');
        if (elements.metaEl) {
          var details = [];
          if (json.source_language) {
            details.push('Detected language: ' + json.source_language.toUpperCase());
          }
          if (json.cached) {
            details.push('Cached result');
          }
          elements.metaEl.textContent = details.join(' • ');
        }
      })
      .catch(function(err) {
        console.error('Document translation error:', err);
        
        // Use the error message from the backend
        var errorMessage = 'This file does not contain extractable text data. Translation is only available for text-based documents.';
        if (err.errorData && err.errorData.error) {
          errorMessage = err.errorData.error;
        } else if (err.message) {
          // Check if it's not just a generic status message
          var statusPattern = /Request failed with status \d+/;
          if (!statusPattern.test(err.message)) {
            errorMessage = err.message;
          }
        }
        
        setModalError(bodyEl, errorMessage);
      });
  }

  function handleTranslateButtonClick(event) {
    event.preventDefault();
    event.stopPropagation();

    var button = event.target.closest('[data-translate-document]');
    if (!button) return;

    var row = button.closest('tr');
    var documentId = button.dataset.documentId || (row && row.dataset ? row.dataset.documentId : null);
    if (!documentId) return;

    var documentName = button.dataset.documentName || (row && row.dataset ? row.dataset.documentName : '');
    var transactionId = button.dataset.transactionId || (row && row.dataset ? row.dataset.transactionId : null);
    var defaultLanguage = button.dataset.targetLanguage || 'en';

    var elements = showModal(documentName);
    if (elements.selectEl) {
      elements.selectEl.value = defaultLanguage;
    }

    requestTranslation(documentId, defaultLanguage, transactionId);
  }

  function initDelegation() {
    if (document.body.dataset.translateDelegated === '1') return;
    document.body.dataset.translateDelegated = '1';

    // Use capture so clicks within stopPropagation wrappers still reach us
    document.body.addEventListener('click', function(event) {
      var button = event.target.closest('[data-translate-document]');
      if (button) {
        handleTranslateButtonClick(event);
      }
    }, true);
    console.log('Document translation event delegation initialized.');
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initDelegation);
  } else {
    initDelegation();
  }

  window.WaafirDocumentTranslate = {
    init: initDelegation,
    open: function(docName, docId, language, transactionId) {
      showModal(docName);
      requestTranslation(docId, language || 'en', transactionId || null);
    }
  };
})();

