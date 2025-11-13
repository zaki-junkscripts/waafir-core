'use strict';

'use strict';

(function() {
  var CACHE = new Map();
  var MODAL_ID = 'waafirDocumentSummaryModal';
  var modalInstance = null;

  function escapeHtml(str) {
    if (!str && str !== 0) return '';
    var div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  function formatInlineMarkdown(text) {
    var escaped = escapeHtml(text);

    escaped = escaped.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, function(_, label, url) {
      return '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + label + '</a>';
    });

    escaped = escaped.replace(/(\*\*|__)(.+?)\1/g, '<strong>$2</strong>');
    escaped = escaped.replace(/(\*|_)([^*_]+?)\1/g, '<em>$2</em>');
    escaped = escaped.replace(/~~(.+?)~~/g, '<s>$1</s>');
    escaped = escaped.replace(/`([^`]+)`/g, '<code>$1</code>');

    return escaped;
  }

  function renderMarkdown(md) {
    if (!md) return '';

    var text = md.replace(/\r\n?/g, '\n');
    var lines = text.split('\n');
    var html = '';
    var inCodeBlock = false;
    var codeLines = [];
    var listType = null;

    function closeList() {
      if (!listType) return;
      html += listType === 'ol' ? '</ol>' : '</ul>';
      listType = null;
    }

    function flushCodeBlock() {
      if (!inCodeBlock) return;
      html += '<pre><code>' + codeLines.join('\n') + '</code></pre>';
      inCodeBlock = false;
      codeLines = [];
    }

    lines.forEach(function(rawLine) {
      var line = rawLine;

      if (line.trim().startsWith('```')) {
        if (inCodeBlock) {
          flushCodeBlock();
        } else {
          closeList();
          inCodeBlock = true;
          codeLines = [];
        }
        return;
      }

      if (inCodeBlock) {
        codeLines.push(escapeHtml(line));
        return;
      }

      if (!line.trim()) {
        closeList();
        html += '<div class="waafir-summary-spacer"></div>';
        return;
      }

      var headingMatch = line.match(/^(#{1,6})\s+(.*)$/);
      if (headingMatch) {
        closeList();
        var level = headingMatch[1].length;
        html += '<h' + level + '>' + formatInlineMarkdown(headingMatch[2]) + '</h' + level + '>';
        return;
      }

      var orderedMatch = line.match(/^\s*\d+\.\s+(.*)$/);
      if (orderedMatch) {
        if (listType !== 'ol') {
          closeList();
          listType = 'ol';
          html += '<ol>';
        }
        html += '<li>' + formatInlineMarkdown(orderedMatch[1]) + '</li>';
        return;
      }

      var bulletMatch = line.match(/^\s*[-*+]\s+(.*)$/);
      if (bulletMatch) {
        if (listType !== 'ul') {
          closeList();
          listType = 'ul';
          html += '<ul>';
        }
        html += '<li>' + formatInlineMarkdown(bulletMatch[1]) + '</li>';
        return;
      }

      closeList();
      html += '<p>' + formatInlineMarkdown(line) + '</p>';
    });

    closeList();
    if (inCodeBlock) {
      flushCodeBlock();
    }

    return html;
  }

  function normalizeResults(json) {
    if (Array.isArray(json)) return json;
    if (json && Array.isArray(json.results)) return json.results;
    if (json && Array.isArray(json.data)) return json.data;
    return json ? [json] : [];
  }

  function extractSummary(results) {
    if (!results || !results.length) return '';

    var primaryFields = ['response', 'answer', 'content', 'snippet', 'text'];
    for (var i = 0; i < results.length; i++) {
      var item = results[i] || {};
      for (var j = 0; j < primaryFields.length; j++) {
        var field = primaryFields[j];
        if (typeof item[field] === 'string' && item[field].trim().length) {
          return item[field];
        }
      }
    }

    var combined = results
      .map(function(item) {
        if (!item) return '';
        var parts = [];
        primaryFields.forEach(function(field) {
          if (typeof item[field] === 'string') {
            parts.push(item[field]);
          }
        });
        return parts.join('\n').trim();
      })
      .filter(Boolean);

    return combined.join('\n\n');
  }

  function getCacheKey(documentId, transactionId) {
    return String(documentId || '') + '|' + String(transactionId || '');
  }

  function ensureModal() {
    var modal = document.getElementById(MODAL_ID);
    if (!modal) {
      modal = document.createElement('div');
      modal.id = MODAL_ID;
      modal.className = 'modal fade waafir-document-summary-modal';
      modal.tabIndex = -1;
      modal.setAttribute('aria-hidden', 'true');
      modal.innerHTML =
        '<div class="modal-dialog modal-xl modal-dialog-centered modal-dialog-scrollable">' +
        '  <div class="modal-content">' +
        '    <div class="modal-header">' +
        '      <h5 class="modal-title waafir-document-summary-title"></h5>' +
        '      <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>' +
        '    </div>' +
        '    <div class="modal-body">' +
        '      <div class="waafir-document-summary-body">' +
        '        <div class="waafir-summary-loading">Summarizing document...</div>' +
        '      </div>' +
        '    </div>' +
        '  </div>' +
        '</div>';
      document.body.appendChild(modal);
    }

    if (!modal.dataset.summaryBound) {
      modal.dataset.summaryBound = '1';
      modal.addEventListener('hidden.bs.modal', function() {
        var bodyEl = modal.querySelector('.waafir-document-summary-body');
        if (bodyEl) {
          bodyEl.innerHTML = '';
        }
      });
      modal.addEventListener('shown.bs.modal', function() {
        var bodyEl = modal.querySelector('.waafir-document-summary-body');
        if (bodyEl) {
          bodyEl.scrollTop = 0;
        }
      });
    }

    return {
      modal: modal,
      titleEl: modal.querySelector('.waafir-document-summary-title'),
      bodyEl: modal.querySelector('.waafir-document-summary-body')
    };
  }

  function showModal(documentName) {
    var elements = ensureModal();
    if (elements.titleEl) {
      elements.titleEl.textContent = documentName ? 'Summary: ' + documentName : 'Document Summary';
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
      elements.modal.scrollTop = 0;
    }

    return elements;
  }

  function setModalLoading(bodyEl) {
    if (!bodyEl) return;
    bodyEl.innerHTML = '<div class="waafir-summary-loading">Summarizing document...</div>';
  }

  function setModalContent(bodyEl, markdown) {
    if (!bodyEl) return;
    bodyEl.innerHTML = renderMarkdown(markdown);
  }

  function setModalError(bodyEl, message) {
    if (!bodyEl) return;
    bodyEl.innerHTML = '<div class="waafir-summary-error">' + escapeHtml(message || 'Unable to generate summary.') + '</div>';
  }

  function fetchSummary(query, params) {
    var searchParams = new URLSearchParams();
    searchParams.set('q', query);

    if (params.documentId) {
      searchParams.set('document_id', params.documentId);
    }
    if (params.transactionId) {
      searchParams.set('transaction_id', params.transactionId);
    }

    return fetch('/search/?' + searchParams.toString(), {
      method: 'GET',
      credentials: 'same-origin',
      headers: {
        'X-Requested-With': 'XMLHttpRequest'
      }
    })
      .then(function(response) {
        if (!response.ok) {
          throw new Error('Request failed with status ' + response.status);
        }
        return response.json();
      })
      .then(function(json) {
        var results = normalizeResults(json);
        return extractSummary(results).trim();
      });
  }

  function resolveTransactionId(button, row) {
    if (button && button.dataset.transactionId) {
      return button.dataset.transactionId;
    }
    if (row && row.dataset && row.dataset.transactionId) {
      return row.dataset.transactionId;
    }
    var ancestor = (button || row) ? (button || row).closest('[data-transaction-id]') : null;
    if (ancestor && ancestor.dataset.transactionId) {
      return ancestor.dataset.transactionId;
    }
    var body = document.body;
    if (body && body.getAttribute('data-transaction-id')) {
      return body.getAttribute('data-transaction-id');
    }
    return null;
  }

  function handleSummaryButtonClick(event) {
    event.preventDefault();
    event.stopPropagation();

    var button = event.currentTarget;
    var row = button.closest('tr');

    var documentId = button.dataset.documentId || (row && row.dataset ? row.dataset.documentId : null);
    var documentName = button.dataset.documentName || (row && row.dataset ? row.dataset.documentName : '');
    var transactionId = resolveTransactionId(button, row);

    var elements = showModal(documentName);
    var bodyEl = elements.bodyEl;

    var cacheKey = getCacheKey(documentId, transactionId);
    if (CACHE.has(cacheKey)) {
      var cached = CACHE.get(cacheKey);
      if (cached) {
        setModalContent(bodyEl, cached);
      } else {
        setModalError(bodyEl, 'No summary available for this document.');
      }
      return;
    }

    var query = 'Summarize this document';
    if (documentName) {
      query += ': ' + documentName;
    } else if (documentId) {
      query += ' (ID: ' + documentId + ')';
    }

    fetchSummary(query, {
      documentId: documentId,
      transactionId: transactionId
    })
      .then(function(summaryText) {
        CACHE.set(cacheKey, summaryText);
        if (summaryText) {
          setModalContent(bodyEl, summaryText);
        } else {
          setModalError(bodyEl, 'No summary available for this document.');
        }
      })
      .catch(function(err) {
        CACHE.set(cacheKey, '');
        console.error('Document summary error:', err);
        setModalError(bodyEl, 'Unable to generate summary right now. Please try again later.');
      });
  }

  function attachSummaryHandlers(root) {
    var context = root || document;
    var buttons = context.querySelectorAll('[data-summarize-document]');
    buttons.forEach(function(button) {
      if (button.dataset.summaryBound === '1') return;
      button.dataset.summaryBound = '1';
      button.addEventListener('click', handleSummaryButtonClick);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() {
      attachSummaryHandlers(document);
    });
  } else {
    attachSummaryHandlers(document);
  }

  window.WaafirDocumentSummary = {
    init: attachSummaryHandlers,
    open: function(docName, docId, transactionId) {
      var elements = showModal(docName);
      fetchSummary('Summarize this document' + (docName ? ': ' + docName : ''), {
        documentId: docId,
        transactionId: transactionId
      })
        .then(function(summaryText) {
          if (summaryText) {
            setModalContent(elements.bodyEl, summaryText);
          } else {
            setModalError(elements.bodyEl, 'No summary available for this document.');
          }
        })
        .catch(function(err) {
          console.error('Document summary error:', err);
          setModalError(elements.bodyEl, 'Unable to generate summary right now. Please try again later.');
        });
    }
  };
})();

