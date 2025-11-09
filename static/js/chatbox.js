(function() {
  'use strict';

  function getContext() {
    var body = document.body;
    var transactionId = '';
    var transactionEl = document.querySelector('.app-pages-content[data-transaction-id]');
    if (transactionEl) {
      transactionId = transactionEl.getAttribute('data-transaction-id') || '';
    }

    return {
      tenantId: body.getAttribute('data-tenant-id') || '',
      dataroomId: body.getAttribute('data-dataroom-id') || '',
      transactionId: transactionId
    };
  }

  function togglePanel(show) {
    var panel = document.getElementById('waafirChatPanel');
    var toggle = document.getElementById('waafirChatToggle');
    if (!panel || !toggle) return;
    
    if (show) {
      panel.classList.add('active');
      panel.setAttribute('aria-hidden', 'false');
      toggle.style.display = 'none';
      // Focus input when opening
      var input = document.getElementById('waafirChatInput');
      if (input) setTimeout(function() { input.focus(); }, 100);
    } else {
      panel.classList.remove('active');
      panel.setAttribute('aria-hidden', 'true');
      toggle.style.display = 'flex';
    }
  }

  function createMessageElement(who) {
    var wrapper = document.createElement('div');
    wrapper.className = 'waafir-msg ' + (who === 'user' ? 'waafir-msg-user' : 'waafir-msg-bot');

    var content = document.createElement('div');
    content.className = 'waafir-msg-text';
    wrapper.appendChild(content);

    return { wrapper: wrapper, content: content };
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

    function flushCodeBlock(forceClose) {
      if (!inCodeBlock) return;
      if (!forceClose) {
        html += '<pre><code>' + codeLines.join('\n') + '</code></pre>';
        inCodeBlock = false;
        codeLines = [];
        return;
      }

      // Force close for streaming scenarios
      html += '<pre><code>' + codeLines.join('\n') + '</code></pre>';
      inCodeBlock = false;
      codeLines = [];
    }

    lines.forEach(function(rawLine) {
      var line = rawLine;

      if (line.trim().startsWith('```')) {
        if (inCodeBlock) {
          flushCodeBlock(false);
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
        html += '<div class="waafir-md-spacer"></div>';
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
      // Force close open code block for partial content
      flushCodeBlock(true);
    }

    return html;
  }

  function streamPlainText(text, element) {
    if (!text) {
      element.textContent = '';
      return;
    }

    var index = 0;
    var chunk = Math.max(2, Math.floor(text.length / 80));

    function step() {
      index = Math.min(text.length, index + chunk);
      element.textContent = text.slice(0, index);
      scrollChatToBottom();
      if (index < text.length) {
        window.requestAnimationFrame(step);
      }
    }

    step();
  }

  function streamMarkdown(text, element) {
    if (!text) {
      element.innerHTML = '';
      return;
    }

    var index = 0;
    var chunk = Math.max(4, Math.floor(text.length / 120));

    function step() {
      index = Math.min(text.length, index + chunk);
      var current = text.slice(0, index);
      element.innerHTML = renderMarkdown(current);
      scrollChatToBottom();
      if (index < text.length) {
        window.requestAnimationFrame(step);
      }
    }

    step();
  }

  function appendMessage(text, who, metaOrOptions, maybeOptions) {
    var body = document.getElementById('waafirChatBody');
    if (!body) return;

    var metaHtml = null;
    var options = {};

    if (metaOrOptions && typeof metaOrOptions === 'object' && !Array.isArray(metaOrOptions)) {
      options = metaOrOptions;
    } else {
      metaHtml = metaOrOptions || null;
      if (maybeOptions && typeof maybeOptions === 'object') {
        options = maybeOptions;
      }
    }

    if (typeof options.markdown === 'undefined') {
      options.markdown = who === 'bot';
    }

    var elements = createMessageElement(who);
    var msg = elements.wrapper;
    var contentEl = elements.content;

    body.appendChild(msg);

    if (options.streaming) {
      if (options.markdown) {
        streamMarkdown(text, contentEl);
      } else {
        streamPlainText(text, contentEl);
      }
    } else if (options.markdown) {
      contentEl.innerHTML = renderMarkdown(text);
    } else {
      contentEl.textContent = text;
    }

    if (metaHtml) {
      var meta = document.createElement('div');
      meta.className = 'waafir-msg-meta';
      meta.innerHTML = metaHtml;
      msg.appendChild(meta);
    }

    scrollChatToBottom();
  }

  function scrollChatToBottom() {
    var body = document.getElementById('waafirChatBody');
    if (body) {
      body.scrollTop = body.scrollHeight;
    }
  }

  function appendTyping() {
    var body = document.getElementById('waafirChatBody');
    if (!body) return;
    
    var t = document.createElement('div');
    t.className = 'waafir-typing';
    t.id = 'waafirTyping';
    t.innerText = 'Searching your documents...';
    body.appendChild(t);
    scrollChatToBottom();
  }

  function removeTyping() {
    var t = document.getElementById('waafirTyping');
    if (t && t.parentNode) {
      t.parentNode.removeChild(t);
    }
  }

  function normalizeResults(json) {
    if (Array.isArray(json)) return json;
    if (json && Array.isArray(json.results)) return json.results;
    if (json && Array.isArray(json.data)) return json.data;
    return json ? [json] : [];
  }

  function escapeHtml(str) {
    if (!str) return '';
    var div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  function formatResultItem(item) {
    var title = item.title || item.name || item.documentName || '';
    var snippet = item.snippet || item.text || item.content || item.answer || item.response || '';

    if (!title) {
      title = snippet ? 'Result' : 'Document';
    }
    var source = item.s3Key || item.source || item.key || '';
    var version = item.versionNumber || item.version || '';
    var meta = [];
    if (source) meta.push('Source: ' + source.split('/').pop());
    if (version) meta.push('v' + version);
    
    var metaLine = meta.length ? '<div class="waafir-msg-meta">' + escapeHtml(meta.join(' • ')) + '</div>' : '';
    var titleHtml = '<strong>' + escapeHtml(title) + '</strong>';
    var snippetHtml = snippet ? '<div>' + escapeHtml(snippet.substring(0, 200)) + (snippet.length > 200 ? '...' : '') + '</div>' : '';
    
    return '<div class="waafir-result">' + titleHtml + snippetHtml + metaLine + '</div>';
  }

  function appendResults(results) {
    var body = document.getElementById('waafirChatBody');
    if (!body) return;
    
    if (
      results.length === 1 &&
      results[0] &&
      typeof results[0].response === 'string' &&
      !results[0].documentName &&
      !results[0].title &&
      !results[0].name
    ) {
      appendMessage(results[0].response, 'bot', { markdown: true, streaming: true });
      return;
    }

    var container = document.createElement('div');
    container.className = 'waafir-msg waafir-msg-bot';
    
    var header = document.createElement('div');
    header.className = 'waafir-msg-text';
    header.innerText = results.length === 1 ? 'Found this in your documents:' : 'Found ' + results.length + ' results:';
    container.appendChild(header);
    
    results.forEach(function(item) {
      var resultDiv = document.createElement('div');
      resultDiv.innerHTML = formatResultItem(item);
      container.appendChild(resultDiv);
    });
    
    body.appendChild(container);
    scrollChatToBottom();
  }

  function onSubmit(evt) {
    evt.preventDefault();
    var input = document.getElementById('waafirChatInput');
    if (!input) return;
    
    var q = (input.value || '').trim();
    if (!q) return;
    
    appendMessage(q, 'user');
    input.value = '';
    appendTyping();

    var ctx = getContext();
    var params = new URLSearchParams();
    params.set('q', q);
    if (ctx.transactionId) {
      params.set('transaction_id', ctx.transactionId);
    }
    var queryString = params.toString();
    var url = '/search/' + (queryString ? ('?' + queryString) : '');

    fetch(url, { 
      method: 'GET', 
      credentials: 'same-origin',
      headers: {
        'X-Requested-With': 'XMLHttpRequest'
      }
    })
      .then(function(r) {
        if (!r.ok) {
          throw new Error('Search request failed: ' + r.status);
        }
        return r.json();
      })
      .then(function(json) {
        removeTyping();
        var results = normalizeResults(json);
        
        if (!results || results.length === 0) {
          appendMessage('I couldn\'t find any relevant information in your documents. Try rephrasing your question or contact the dataroom owner for more details.', 'bot');
          return;
        }
        
        appendResults(results);
      })
      .catch(function(err) {
        console.error('Chatbox search error:', err);
        removeTyping();
        appendMessage('Sorry, I encountered an error searching your documents. Please try again in a moment.', 'bot');
      });
  }

  // Initialize on DOM ready
  document.addEventListener('DOMContentLoaded', function() {
    var toggle = document.getElementById('waafirChatToggle');
    var close = document.getElementById('waafirChatClose');
    var form = document.getElementById('waafirChatForm');
    
    if (toggle) {
      toggle.addEventListener('click', function() { 
        togglePanel(true); 
      });
    }
    
    if (close) {
      close.addEventListener('click', function() { 
        togglePanel(false); 
      });
    }
    
    if (form) {
      form.addEventListener('submit', onSubmit);
    }

    // Close on escape key
    document.addEventListener('keydown', function(e) {
      if (e.key === 'Escape') {
        var panel = document.getElementById('waafirChatPanel');
        if (panel && panel.classList.contains('active')) {
          togglePanel(false);
        }
      }
    });
  });
})();
