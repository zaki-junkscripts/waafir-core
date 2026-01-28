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

    function isTableDivider(line) {
      if (!line) return false;
      var trimmed = line.trim();
      if (!trimmed) return false;
      trimmed = trimmed.replace(/^\|/, '').replace(/\|$/, '');
      if (!trimmed) return false;
      var parts = trimmed.split('|');
      return parts.every(function(part) {
        return /^:?-{3,}:?$/.test(part.trim());
      });
    }

    function isTableRow(line) {
      if (!line) return false;
      if (line.indexOf('|') === -1) return false;
      var trimmed = line.trim();
      if (!trimmed) return false;
      // Check if it's a table row by ensuring it has at least 2 pipe-separated cells
      trimmed = trimmed.replace(/^\|/, '').replace(/\|$/, '');
      var parts = trimmed.split('|');
      return parts.length >= 2 && parts.some(function(part) {
        return part.trim().length > 0;
      });
    }

    function splitTableCells(line) {
      var trimmed = (line || '').trim();
      trimmed = trimmed.replace(/^\|/, '').replace(/\|$/, '');
      if (!trimmed) return [];
      return trimmed.split('|').map(function(cell) {
        return cell.trim();
      });
    }

    function parseAlignment(line) {
      var trimmed = (line || '').trim();
      trimmed = trimmed.replace(/^\|/, '').replace(/\|$/, '');
      if (!trimmed) return [];
      return trimmed.split('|').map(function(segment) {
        var cell = segment.trim();
        var left = cell.startsWith(':');
        var right = cell.endsWith(':');
        if (left && right) return 'center';
        if (right) return 'right';
        return 'left';
      });
    }

    function renderTable(headerCells, bodyRows, alignments) {
      if (!headerCells.length) return '';
      var tableHtml = '<div class="waafir-md-table-wrapper"><table class="table table-sm table-bordered waafir-md-table"><thead><tr>';
      headerCells.forEach(function(cell, index) {
        var align = alignments[index] || 'left';
        tableHtml += '<th style="text-align:' + align + ';">' + formatInlineMarkdown(cell) + '</th>';
      });
      tableHtml += '</tr></thead>';
      if (bodyRows.length) {
        tableHtml += '<tbody>';
        bodyRows.forEach(function(row) {
          tableHtml += '<tr>';
          for (var i = 0; i < headerCells.length; i++) {
            var value = row[i] || '';
            var align = alignments[i] || 'left';
            tableHtml += '<td style="text-align:' + align + ';">' + formatInlineMarkdown(value) + '</td>';
          }
          tableHtml += '</tr>';
        });
        tableHtml += '</tbody>';
      }
      tableHtml += '</table></div>';
      return tableHtml;
    }

    for (var index = 0; index < lines.length; index++) {
      var rawLine = lines[index];
      var line = rawLine;

      if (line.trim().startsWith('```')) {
        if (inCodeBlock) {
          flushCodeBlock();
        } else {
          closeList();
          inCodeBlock = true;
          codeLines = [];
        }
        continue;
      }

      if (inCodeBlock) {
        codeLines.push(escapeHtml(line));
        continue;
      }

      if (!line.trim()) {
        closeList();
        html += '<div class="waafir-summary-spacer"></div>';
        continue;
      }

      if (
        isTableRow(line) &&
        index + 1 < lines.length &&
        isTableDivider(lines[index + 1])
      ) {
        closeList();
        var headerCells = splitTableCells(line);
        var alignments = parseAlignment(lines[index + 1]);
        var bodyRows = [];
        var walker = index + 2;
        while (walker < lines.length) {
          var possibleRow = lines[walker];
          if (!possibleRow.trim()) {
            if (walker + 1 < lines.length && isTableRow(lines[walker + 1])) {
              walker += 1;
              continue;
            }
            break;
          }
          if (!isTableRow(possibleRow)) {
            break;
          }
          bodyRows.push(splitTableCells(possibleRow));
          walker += 1;
        }
        html += renderTable(headerCells, bodyRows, alignments);
        index = walker - 1;
        continue;
      }

      var headingMatch = line.match(/^(#{1,6})\s+(.*)$/);
      if (headingMatch) {
        closeList();
        var level = headingMatch[1].length;
        html += '<h' + level + '>' + formatInlineMarkdown(headingMatch[2]) + '</h' + level + '>';
        continue;
      }

      var orderedMatch = line.match(/^\s*\d+\.\s+(.*)$/);
      if (orderedMatch) {
        if (listType !== 'ol') {
          closeList();
          listType = 'ol';
          html += '<ol>';
        }
        html += '<li>' + formatInlineMarkdown(orderedMatch[1]) + '</li>';
        continue;
      }

      var bulletMatch = line.match(/^\s*[-*+]\s+(.*)$/);
      if (bulletMatch) {
        if (listType !== 'ul') {
          closeList();
          listType = 'ul';
          html += '<ul>';
        }
        html += '<li>' + formatInlineMarkdown(bulletMatch[1]) + '</li>';
        continue;
      }

      closeList();
      html += '<p>' + formatInlineMarkdown(line) + '</p>';
    }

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
          return filterSummaryContent(item[field]);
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

    return filterSummaryContent(combined.join('\n\n'));
  }

  function filterSummaryContent(text) {
    if (!text) return '';
    
    // Remove the "Suggested VDR Folder Path" section
    var filtered = text.replace(/\*\*Suggested VDR Folder Path:\*\*[\s\S]*?(?=\*\*Key Highlights:|---$|$)/gi, '');
    
    // Remove leading and trailing ---
    filtered = filtered.replace(/^---\s*\n?/gm, '');
    filtered = filtered.replace(/\n?\s*---$/gm, '');
    
    // Remove "Summary:" or "**Summary:**" heading
    filtered = filtered.replace(/^\*\*Summary:\*\*\s*\n?/gm, '');
    filtered = filtered.replace(/^Summary:\s*\n?/gm, '');
    
    // Clean up any extra line breaks
    filtered = filtered.replace(/\n{3,}/g, '\n\n');
    
    return filtered.trim();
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
        '      <div class="d-flex align-items-center gap-2 ms-auto">' +
        '        <button type="button" class="btn btn-sm btn-outline-primary waafir-summary-refresh">' +
        '          <i class="bi bi-arrow-clockwise me-1"></i>Re-summarize' +
        '        </button>' +
        '        <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>' +
        '      </div>' +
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
      
      // Add refresh button handler
      var refreshBtn = modal.querySelector('.waafir-summary-refresh');
      if (refreshBtn) {
        refreshBtn.addEventListener('click', function() {
          var documentId = modal.dataset.currentDocId;
          var documentName = modal.dataset.currentDocName;
          var transactionId = modal.dataset.currentTransactionId;
          
          if (documentId) {
            // Clear cache for this document
            var cacheKey = getCacheKey(documentId, transactionId);
            CACHE.delete(cacheKey);
            
            // Re-fetch summary
            var bodyEl = modal.querySelector('.waafir-document-summary-body');
            setModalLoading(bodyEl);
            
            fetchSummary('summary', {
              documentId: documentId,
              transactionId: transactionId
            })
              .then(function(data) {
                var summaryText = '';
                var sourcesHtml = '';

                if (typeof data === 'string') {
                    summaryText = data;
                } else if (data && typeof data === 'object') {
                    var results = normalizeResults(data);
                    summaryText = extractSummary(results).trim();

                    if (data.citations && Array.isArray(data.citations) && data.citations.length > 0) {
                        sourcesHtml = '<div class="waafir-summary-sources mt-4 border-top pt-3">' +
                            '<h6 class="font-weight-bold mb-2">Sources</h6>' +
                            '<ul class="list-unstyled mb-0">';
                        
                        data.citations.forEach(function(citation) {
                            var sourceName = citation.source_name || citation.source || 'Unknown Source';
                            if (sourceName.length > 50) {
                                sourceName = sourceName.substring(0, 47) + '...';
                            }
                            
                            sourcesHtml += '<li class="mb-1 text-muted small">' +
                                '<i class="bi bi-file-earmark-text me-2"></i>' +
                                escapeHtml(sourceName) +
                                '</li>';
                        });
                        sourcesHtml += '</ul></div>';
                    }
                }

                var fullContent = summaryText;
                if (sourcesHtml) {
                    fullContent += sourcesHtml;
                }

                CACHE.set(cacheKey, fullContent);
                
                if (summaryText) {
                  setModalContent(bodyEl, summaryText);
                  if (sourcesHtml) {
                      var sourcesDiv = document.createElement('div');
                      sourcesDiv.innerHTML = sourcesHtml;
                      bodyEl.appendChild(sourcesDiv.firstChild);
                  }
                } else {
                  setModalError(bodyEl, 'No summary available for this document.');
                }
              })
              .catch(function(err) {
                console.error('Document summary refresh error:', err);
                
                // Try to extract error message from response
                var errorMessage = 'This file does not contain extractable text data. Summary is only available for text-based documents.';
                
                // Check for error message in multiple places
                if (err.errorData && err.errorData.error) {
                  // Use error data from fetchSummary's error handling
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
        });
      }
    }

    return {
      modal: modal,
      titleEl: modal.querySelector('.waafir-document-summary-title'),
      bodyEl: modal.querySelector('.waafir-document-summary-body')
    };
  }

  function showModal(documentName, documentId, transactionId) {
    var elements = ensureModal();
    if (elements.titleEl) {
      elements.titleEl.textContent = documentName ? 'Summary: ' + documentName : 'Document Summary';
    }
    setModalLoading(elements.bodyEl);
    
    // Store context for refresh button
    elements.modal.dataset.currentDocId = documentId || '';
    elements.modal.dataset.currentDocName = documentName || '';
    elements.modal.dataset.currentTransactionId = transactionId || '';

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
    searchParams.set('type', 'summary');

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
          // Try to extract error message from response
          return response.json().then(function(errorData) {
            // Extract the actual error message
            var errorMessage = errorData.error || 'This file does not contain extractable text data. Summary is only available for text-based documents.';
            var error = new Error(errorMessage);
            error.response = response;
            error.errorData = errorData;
            throw error;
          }).catch(function(parseErr) {
            // If JSON parsing fails, try to get text response
            return response.text().then(function(text) {
              var errorMessage = text || 'This file does not contain extractable text data. Summary is only available for text-based documents.';
              var error = new Error(errorMessage);
              error.response = response;
              throw error;
            }).catch(function() {
              // Final fallback
              var error = new Error('This file does not contain extractable text data. Summary is only available for text-based documents.');
              error.response = response;
              throw error;
            });
          });
        }
        return response.json();
      })
      .then(function(json) {
        // Handle 'processing' status when metadata extraction is in progress
        if (json && json.status === 'processing') {
          json._isProcessing = true;
        }
        return json;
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

    var button = event.target.closest('[data-summarize-document]');
    if (!button) return;

    var row = button.closest('tr');

    var documentId = button.dataset.documentId || (row && row.dataset ? row.dataset.documentId : null);
    var documentName = button.dataset.documentName || (row && row.dataset ? row.dataset.documentName : '');
    var transactionId = resolveTransactionId(button, row);

    console.log('Summary button clicked:', {
      button: button,
      buttonDataset: button.dataset,
      extractedDocId: documentId,
      extractedDocName: documentName,
      transactionId: transactionId
    });

    var elements = showModal(documentName, documentId, transactionId);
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

    var query = 'summary';

    console.log('Fetching summary for:', { documentId: documentId, transactionId: transactionId }); // Debug logging

    fetchSummary(query, {
      documentId: documentId,
      transactionId: transactionId
    })
      .then(function(data) {
        var summaryText = '';
        var sourcesHtml = '';

        if (typeof data === 'string') {
            summaryText = data;
        } else if (data && typeof data === 'object') {
            // Handle processing status - extraction is in progress
            if (data._isProcessing || data.status === 'processing') {
              bodyEl.innerHTML = '<div class="waafir-summary-loading">' +
                '<i class="bi bi-hourglass-split me-2"></i>' +
                (data.message || 'Document analysis in progress. Please wait...') +
                '</div>';
              // Auto-retry after 3 seconds
              setTimeout(function() {
                handleSummaryButtonClick({ target: button, preventDefault: function(){}, stopPropagation: function(){} });
              }, 3000);
              return;
            }
            
            // Extract summary text
            var results = normalizeResults(data);
            summaryText = extractSummary(results).trim();

            // Extract sources
            if (data.citations && Array.isArray(data.citations) && data.citations.length > 0) {
                sourcesHtml = '<div class="waafir-summary-sources mt-4 border-top pt-3">' +
                    '<h6 class="font-weight-bold mb-2">Sources</h6>' +
                    '<ul class="list-unstyled mb-0">';
                
                data.citations.forEach(function(citation) {
                    var sourceName = citation.source_name || citation.source || 'Unknown Source';
                    // Clean up source name if it looks like a filename
                    if (sourceName.length > 50) {
                        sourceName = sourceName.substring(0, 47) + '...';
                    }
                    
                    sourcesHtml += '<li class="mb-1 text-muted small">' +
                        '<i class="bi bi-file-earmark-text me-2"></i>' +
                        escapeHtml(sourceName) +
                        '</li>';
                });
                sourcesHtml += '</ul></div>';
            }
        }

        var fullContent = summaryText;
        if (sourcesHtml) {
            fullContent += sourcesHtml;
        }

        CACHE.set(cacheKey, fullContent);
        
        if (summaryText) {
          setModalContent(bodyEl, summaryText); // Render markdown first
          if (sourcesHtml) {
              // Append sources HTML safely
              var sourcesDiv = document.createElement('div');
              sourcesDiv.innerHTML = sourcesHtml;
              bodyEl.appendChild(sourcesDiv.firstChild);
          }
        } else {
          setModalError(bodyEl, 'No summary available for this document.');
        }
      })
      .catch(function(err) {
        CACHE.set(cacheKey, '');
        console.error('Document summary error:', err);
        
        // Try to extract error message from response
        var errorMessage = 'This file does not contain extractable text data. Summary is only available for text-based documents.';
        
        // Check for error message in multiple places
        if (err.errorData && err.errorData.error) {
          // Use error data from fetchSummary's error handling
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

  function initDelegation() {
    if (document.body.dataset.summaryDelegated === '1') return;
    document.body.dataset.summaryDelegated = '1';

    // Use capture so we still catch clicks wrapped in stopPropagation handlers
    document.body.addEventListener('click', function(event) {
      var button = event.target.closest('[data-summarize-document]');
      if (button) {
        handleSummaryButtonClick(event);
      }
    }, true);
    console.log('Document summary event delegation initialized.');
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initDelegation);
  } else {
    initDelegation();
  }

  window.WaafirDocumentSummary = {
    init: initDelegation,
    open: function(docName, docId, transactionId) {
      var elements = showModal(docName, docId, transactionId);
      fetchSummary('summary', {
        documentId: docId,
        transactionId: transactionId
      })
        .then(function(data) {
          var summaryText = '';
          var sourcesHtml = '';

          if (typeof data === 'string') {
              summaryText = data;
          } else if (data && typeof data === 'object') {
              // Extract summary text
              var results = normalizeResults(data);
              summaryText = extractSummary(results).trim();

              // Extract sources
              if (data.citations && Array.isArray(data.citations) && data.citations.length > 0) {
                  sourcesHtml = '<div class="waafir-summary-sources mt-4 border-top pt-3">' +
                      '<h6 class="font-weight-bold mb-2">Sources</h6>' +
                      '<ul class="list-unstyled mb-0">';
                  
                  data.citations.forEach(function(citation) {
                      var sourceName = citation.source_name || citation.source || 'Unknown Source';
                      // Clean up source name if it looks like a filename
                      if (sourceName.length > 50) {
                          sourceName = sourceName.substring(0, 47) + '...';
                      }
                      
                      sourcesHtml += '<li class="mb-1 text-muted small">' +
                          '<i class="bi bi-file-earmark-text me-2"></i>' +
                          escapeHtml(sourceName) +
                          '</li>';
                  });
                  sourcesHtml += '</ul></div>';
              }
          }

          if (summaryText) {
            setModalContent(elements.bodyEl, summaryText);
            if (sourcesHtml) {
                var sourcesDiv = document.createElement('div');
                sourcesDiv.innerHTML = sourcesHtml;
                elements.bodyEl.appendChild(sourcesDiv.firstChild);
            }
          } else {
            setModalError(elements.bodyEl, 'No summary available for this document.');
          }
        })
        .catch(function(err) {
          console.error('Document summary error:', err);
          
          // Try to extract error message from response
          var errorMessage = 'This file does not contain extractable text data. Summary is only available for text-based documents.';
          
          // Check for error message in multiple places
          if (err.errorData && err.errorData.error) {
            // Use error data from fetchSummary's error handling
            errorMessage = err.errorData.error;
          } else if (err.message) {
            // Check if it's not just a generic status message
            var statusPattern = /Request failed with status \d+/;
            if (!statusPattern.test(err.message)) {
              errorMessage = err.message;
            }
          }
          
          setModalError(elements.bodyEl, errorMessage);
        });
    }
  };
})();

