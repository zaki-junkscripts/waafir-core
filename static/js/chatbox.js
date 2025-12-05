(function () {
  'use strict';

  var state = {
    isOpen: false,
    messages: [],
    storageKey: null,
    currentContext: null,
  };

  var elements = {
    sidebar: null,
    overlay: null,
    toggleButtons: [],
    closeButton: null,
    handle: null,
    chatBody: null,
    contextLabel: null,
    hero: null,
    form: null,
    input: null,
  };

  var typingEl = null;

  document.addEventListener('DOMContentLoaded', init);

  function init() {
    elements.sidebar = document.getElementById('waafirAiSidebar');
    elements.overlay = document.getElementById('waafirAiOverlay');
    elements.toggleButtons = Array.prototype.slice.call(document.querySelectorAll('[data-waafir-ai-toggle]'));
    elements.closeButton = document.getElementById('waafirAiClose');
    elements.handle = document.getElementById('waafirAiHandle');
    elements.chatBody = document.getElementById('waafirChatBody');
    elements.contextLabel = document.getElementById('waafirContextLabel');
    elements.hero = document.getElementById('waafirAiHero');
    elements.form = document.getElementById('waafirChatForm');
    elements.input = document.getElementById('waafirChatInput');

    if (!elements.sidebar || !elements.chatBody || !elements.form) {
      return;
    }

    bindEvents();
  }

  function bindEvents() {
    elements.toggleButtons.forEach(function (button) {
      button.addEventListener('click', openSidebar);
    });

    if (elements.overlay) {
      elements.overlay.addEventListener('click', closeSidebar);
    }

    if (elements.closeButton) {
      elements.closeButton.addEventListener('click', closeSidebar);
    }

    if (elements.form) {
      elements.form.addEventListener('submit', handleSend);
    }

    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') {
        closeSidebar();
      }
    });
  }

  function openSidebar() {
    if (!elements.sidebar || state.isOpen) {
      syncContext();
      focusInput();
      return;
    }

    syncContext();
    elements.sidebar.classList.add('open');
    elements.sidebar.setAttribute('aria-hidden', 'false');
    if (elements.overlay) {
      elements.overlay.classList.add('visible');
    }
    if (elements.handle) {
      elements.handle.classList.add('hidden');
    }
    state.isOpen = true;
    focusInput();
  }

  function closeSidebar() {
    if (!elements.sidebar || !state.isOpen) {
      return;
    }
    elements.sidebar.classList.remove('open');
    elements.sidebar.setAttribute('aria-hidden', 'true');
    if (elements.overlay) {
      elements.overlay.classList.remove('visible');
    }
    if (elements.handle) {
      elements.handle.classList.remove('hidden');
    }
    state.isOpen = false;
  }

  function focusInput() {
    if (elements.input) {
      window.setTimeout(function () {
        elements.input.focus();
      }, 120);
    }
  }

  function handleSend(event) {
    event.preventDefault();
    if (!elements.input) {
      return;
    }

    var question = (elements.input.value || '').trim();
    if (!question) {
      return;
    }

    var context = syncContext();

    elements.input.value = '';
    addMessage({
      role: 'user',
      type: 'text',
      content: question,
    });

    appendTypingIndicator();

    var params = new URLSearchParams();
    params.set('q', question);
    if (context.transactionId) {
      params.set('transaction_id', context.transactionId);
    }

    fetch('/search/?' + params.toString(), {
      method: 'GET',
      credentials: 'same-origin',
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
      },
    })
      .then(function (response) {
        if (!response.ok) {
          return response
            .json()
            .catch(function () {
              return {};
            })
            .then(function (errorPayload) {
              var message =
                (errorPayload && (errorPayload.detail || errorPayload.error)) || 'Search service returned an error.';
              throw new Error(message);
            });
        }
        return response.json();
      })
      .then(function (json) {
        removeTypingIndicator();
        if (json && json.error) {
          throw new Error(json.error);
        }
        var results = normalizeResults(json);
        if (!results || !results.length) {
          addMessage({
            role: 'assistant',
            type: 'text',
            content: "I couldn't find anything relevant in your documents. Try a different keyword or ask another question.",
          });
          return;
        }

        if (
          results.length === 1 &&
          results[0] &&
          typeof results[0].response === 'string' &&
          !results[0].documentName &&
          !results[0].title &&
          !results[0].name
        ) {
          addMessage({
            role: 'assistant',
            type: 'markdown',
            content: results[0].response,
            payload: {
              citations: json.citations || []
            }
          });
          return;
        }

        addMessage({
          role: 'assistant',
          type: 'results',
          content: results.length === 1 ? 'Here is what I found in your documents:' : 'I found ' + results.length + ' results:',
          payload: { 
            results: results,
            citations: json.citations || [] 
          },
        });
      })
      .catch(function (error) {
        console.error('Waafir search error:', error);
        removeTypingIndicator();
        var friendlyMessage = error && error.message ? error.message : 'Something went wrong while searching your documents.';
        if (/validationexception/i.test(friendlyMessage) || /column .* does not exist/i.test(friendlyMessage)) {
          friendlyMessage = 'Search is temporarily unavailable while we update the workspace index. Please try again shortly.';
        }
        addMessage({
          role: 'assistant',
          type: 'text',
          content: friendlyMessage,
        });
      });
  }

  function syncContext() {
    var context = getContext();
    state.currentContext = context;

    if (elements.contextLabel) {
      var contextMessage = context.transactionId
        ? 'You are searching in ' + (context.transactionName || 'this transaction')
        : 'You are searching in your dataroom';
      elements.contextLabel.innerHTML = '<i class="bi bi-search"></i> ' + contextMessage;
    }

    var key = computeStorageKey(context);
    if (state.storageKey !== key) {
      state.storageKey = key;
      loadConversation();
      renderConversation();
    }

    return context;
  }

  function computeStorageKey(context) {
    var tenantPart = context.tenantId || 'tenant';
    var dataroomPart = context.dataroomId || 'workspace';
    return ['waafir-ai', tenantPart, dataroomPart].join(':');
  }

  function loadConversation() {
    state.messages = [];
    if (!state.storageKey) {
      return;
    }

    try {
      var raw = window.localStorage.getItem(state.storageKey);
      if (!raw) {
        return;
      }
      var parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        state.messages = parsed.filter(isValidMessage);
      }
    } catch (error) {
      console.warn('Failed to load Waafir AI conversation:', error);
      state.messages = [];
    }
  }

  function saveConversation() {
    if (!state.storageKey) {
      return;
    }
    try {
      window.localStorage.setItem(state.storageKey, JSON.stringify(state.messages));
    } catch (error) {
      console.warn('Failed to persist Waafir AI conversation:', error);
    }
  }

  function renderConversation() {
    if (!elements.chatBody) {
      return;
    }
    elements.chatBody.innerHTML = '';
    state.messages.forEach(function (message) {
      elements.chatBody.appendChild(createMessageElement(message));
    });
    toggleHero();
    scrollChatToBottom();
  }

  function addMessage(message) {
    var normalized = normalizeMessage(message);
    state.messages.push(normalized);
    saveConversation();

    if (elements.chatBody) {
      elements.chatBody.appendChild(createMessageElement(normalized));
      toggleHero();
      scrollChatToBottom();
    }
  }

  function normalizeMessage(message) {
    var now = new Date().toISOString();
    return {
      role: message.role === 'user' ? 'user' : 'assistant',
      type: message.type || 'text',
      content: message.content || '',
      payload: message.payload || {},
      created_at: message.created_at || now,
    };
  }

  function createMessageElement(message) {
    var wrapper = document.createElement('div');
    wrapper.className = 'waafir-msg ' + (message.role === 'user' ? 'waafir-msg-user' : 'waafir-msg-bot');

    var content = document.createElement('div');
    content.className = 'waafir-msg-text';
    wrapper.appendChild(content);

    if (message.type === 'markdown') {
      content.innerHTML = renderMarkdown(message.content || '');
      
      // Render citations if present
      if (message.payload && message.payload.citations && Array.isArray(message.payload.citations) && message.payload.citations.length > 0) {
        var citationsDiv = document.createElement('div');
        citationsDiv.className = 'waafir-citations mt-3 pt-2 border-top';
        var citationsHeader = document.createElement('h6');
        citationsHeader.className = 'small font-weight-bold mb-2 text-muted';
        citationsHeader.textContent = 'Sources:';
        citationsDiv.appendChild(citationsHeader);
        
        var citationsList = document.createElement('ul');
        citationsList.className = 'list-unstyled mb-0 small';
        
        message.payload.citations.forEach(function(citation) {
            var sourceName = citation.source_name || citation.source || 'Unknown Source';
            if (sourceName.length > 50) {
                sourceName = sourceName.substring(0, 47) + '...';
            }
            var li = document.createElement('li');
            li.className = 'mb-1 text-muted';
            li.innerHTML = '<i class="bi bi-file-earmark-text me-2"></i>' + escapeHtml(sourceName);
            citationsList.appendChild(li);
        });
        
        citationsDiv.appendChild(citationsList);
        content.appendChild(citationsDiv);
      }
    } else if (message.type === 'results' && message.payload && Array.isArray(message.payload.results)) {
      if (message.content) {
        var header = document.createElement('p');
        header.textContent = message.content;
        content.appendChild(header);
      }
      message.payload.results.forEach(function (item) {
        var result = document.createElement('div');
        result.className = 'waafir-result';
        result.innerHTML = formatResultItem(item);
        content.appendChild(result);
      });

      // Render citations if present
      if (message.payload.citations && Array.isArray(message.payload.citations) && message.payload.citations.length > 0) {
        var citationsDiv = document.createElement('div');
        citationsDiv.className = 'waafir-citations mt-3 pt-2 border-top';
        var citationsHeader = document.createElement('h6');
        citationsHeader.className = 'small font-weight-bold mb-2 text-muted';
        citationsHeader.textContent = 'Sources:';
        citationsDiv.appendChild(citationsHeader);
        
        var citationsList = document.createElement('ul');
        citationsList.className = 'list-unstyled mb-0 small';
        
        message.payload.citations.forEach(function(citation) {
            var sourceName = citation.source_name || citation.source || 'Unknown Source';
            if (sourceName.length > 50) {
                sourceName = sourceName.substring(0, 47) + '...';
            }
            var li = document.createElement('li');
            li.className = 'mb-1 text-muted';
            li.innerHTML = '<i class="bi bi-file-earmark-text me-2"></i>' + escapeHtml(sourceName);
            citationsList.appendChild(li);
        });
        
        citationsDiv.appendChild(citationsList);
        content.appendChild(citationsDiv);
      }
    } else {
      content.innerHTML = formatInlineMarkdown(message.content || '');
    }

    var timestamp = formatTimestamp(message.created_at);
    if (timestamp) {
      var meta = document.createElement('div');
      meta.className = 'waafir-msg-meta';
      meta.textContent = timestamp;
      wrapper.appendChild(meta);
    }

    return wrapper;
  }

  function toggleHero() {
    if (!elements.hero) {
      return;
    }
    if (state.messages.length === 0) {
      elements.hero.style.display = '';
    } else {
      elements.hero.style.display = 'none';
    }
  }

  function appendTypingIndicator() {
    if (!elements.chatBody) {
      return;
    }
    removeTypingIndicator();
    typingEl = document.createElement('div');
    typingEl.className = 'waafir-typing';
    typingEl.innerHTML = '<span class="waafir-typing-dot"></span><span>Searching...</span>';
    elements.chatBody.appendChild(typingEl);
    scrollChatToBottom();
  }

  function removeTypingIndicator() {
    if (typingEl && typingEl.parentNode) {
      typingEl.parentNode.removeChild(typingEl);
    }
    typingEl = null;
  }

  function scrollChatToBottom() {
    if (!elements.chatBody) {
      return;
    }
    elements.chatBody.scrollTop = elements.chatBody.scrollHeight;
  }

  function getContext() {
    var body = document.body;
    var tenantId = body ? body.getAttribute('data-tenant-id') || '' : '';
    var dataroomId = body ? body.getAttribute('data-dataroom-id') || '' : '';

    var transactionEl =
      document.querySelector('.app-pages-content[data-transaction-id]') ||
      document.querySelector('[data-transaction-id]');

    var transactionId = '';
    var transactionName = '';
    if (transactionEl) {
      transactionId = transactionEl.getAttribute('data-transaction-id') || '';
      transactionName = transactionEl.getAttribute('data-transaction-name') || '';
    }

    return {
      tenantId: tenantId,
      dataroomId: dataroomId,
      transactionId: transactionId,
      transactionName: transactionName,
    };
  }

  function normalizeResults(json) {
    if (Array.isArray(json)) {
      return json;
    }
    if (json && Array.isArray(json.results)) {
      return json.results;
    }
    if (json && Array.isArray(json.data)) {
      return json.data;
    }
    return json ? [json] : [];
  }

  function formatResultItem(item) {
    var title = item.title || item.name || item.documentName || '';
    var snippet = item.snippet || item.text || item.content || item.answer || item.response || '';
    if (!title) {
      title = snippet ? 'Result' : 'Document';
    }

    var parts = [];
    var source = item.s3Key || item.source || item.key || '';
    if (source) {
      var segments = source.split('/');
      parts.push(segments[segments.length - 1]);
    }
    if (item.versionNumber || item.version) {
      parts.push('v' + (item.versionNumber || item.version));
    }

    var meta = parts.length ? '<div class="waafir-msg-meta">' + escapeHtml(parts.join(' • ')) + '</div>' : '';
    var snippetHtml = snippet
      ? '<div>' + escapeHtml(snippet.substring(0, 220)) + (snippet.length > 220 ? '…' : '') + '</div>'
      : '';

    return '<strong>' + escapeHtml(title) + '</strong>' + snippetHtml + meta;
  }

  function renderMarkdown(text) {
    if (!text) {
      return '';
    }
    var normalized = text.replace(/\r\n?/g, '\n');
    var lines = normalized.split('\n');
    var html = '';
    var inCode = false;
    var codeLines = [];
    var listType = null;

    function closeList() {
      if (listType) {
        html += listType === 'ol' ? '</ol>' : '</ul>';
        listType = null;
      }
    }

    function flushCode() {
      if (!inCode) {
        return;
      }
      html += '<pre><code>' + codeLines.join('\n') + '</code></pre>';
      inCode = false;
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
      var tableHtml = '<div class="waafir-md-table-wrapper" style="overflow-x: auto; -webkit-overflow-scrolling: touch;"><table class="table table-sm table-bordered waafir-md-table" style="min-width: 100%;"><thead><tr>';
      headerCells.forEach(function(cell, index) {
        var align = alignments[index] || 'left';
        tableHtml += '<th style="text-align:' + align + '; white-space: nowrap;">' + formatInlineMarkdown(cell) + '</th>';
      });
      tableHtml += '</tr></thead>';
      if (bodyRows.length) {
        tableHtml += '<tbody>';
        bodyRows.forEach(function(row) {
          tableHtml += '<tr>';
          for (var i = 0; i < headerCells.length; i++) {
            var value = row[i] || '';
            var align = alignments[i] || 'left';
            tableHtml += '<td style="text-align:' + align + '; white-space: nowrap;">' + formatInlineMarkdown(value) + '</td>';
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
        if (inCode) {
          flushCode();
        } else {
          closeList();
          inCode = true;
          codeLines = [];
        }
        continue;
      }

      if (inCode) {
        codeLines.push(escapeHtml(line));
        continue;
      }

      if (!line.trim()) {
        closeList();
        html += '<div class="waafir-md-spacer"></div>';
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

      var heading = line.match(/^(#{1,6})\s+(.*)$/);
      if (heading) {
        closeList();
        var level = heading[1].length;
        html += '<h' + level + '>' + formatInlineMarkdown(heading[2]) + '</h' + level + '>';
        continue;
      }

      var ordered = line.match(/^\s*\d+\.\s+(.*)$/);
      if (ordered) {
        if (listType !== 'ol') {
          closeList();
          listType = 'ol';
          html += '<ol>';
        }
        html += '<li>' + formatInlineMarkdown(ordered[1]) + '</li>';
        continue;
      }

      var bullet = line.match(/^\s*[-*+]\s+(.*)$/);
      if (bullet) {
        if (listType !== 'ul') {
          closeList();
          listType = 'ul';
          html += '<ul>';
        }
        html += '<li>' + formatInlineMarkdown(bullet[1]) + '</li>';
        continue;
      }

      closeList();
      html += '<p>' + formatInlineMarkdown(line) + '</p>';
    }

    closeList();
    if (inCode) {
      flushCode();
    }

    return html;
  }

  function formatInlineMarkdown(text) {
    var escaped = escapeHtml(text);
    escaped = escaped.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, function (_, label, url) {
      return '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + label + '</a>';
    });
    escaped = escaped.replace(/(\*\*|__)(.+?)\1/g, '<strong>$2</strong>');
    escaped = escaped.replace(/(\*|_)([^*_]+?)\1/g, '<em>$2</em>');
    escaped = escaped.replace(/~~(.+?)~~/g, '<s>$1</s>');
    escaped = escaped.replace(/`([^`]+)`/g, '<code>$1</code>');
    return escaped;
  }

  function escapeHtml(text) {
    var div = document.createElement('div');
    div.textContent = text == null ? '' : String(text);
    return div.innerHTML;
  }

  function formatTimestamp(isoString) {
    if (!isoString) {
      return '';
    }
    try {
      var date = new Date(isoString);
      if (Number.isNaN(date.getTime())) {
        return '';
      }
      return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch (error) {
      return '';
    }
  }

  function isValidMessage(message) {
    return (
      message &&
      (message.role === 'user' || message.role === 'assistant') &&
      typeof message.content === 'string'
    );
  }
})();

