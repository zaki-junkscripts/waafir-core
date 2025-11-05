(function() {
  'use strict';

  function getContext() {
    var body = document.body;
    return {
      tenantId: body.getAttribute('data-tenant-id') || '',
      dataroomId: body.getAttribute('data-dataroom-id') || ''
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

  function appendMessage(text, who, metaHtml) {
    var body = document.getElementById('waafirChatBody');
    if (!body) return;
    
    var msg = document.createElement('div');
    msg.className = 'waafir-msg ' + (who === 'user' ? 'waafir-msg-user' : 'waafir-msg-bot');
    
    var textNode = document.createTextNode(text);
    msg.appendChild(textNode);
    
    if (metaHtml) {
      var meta = document.createElement('div');
      meta.className = 'waafir-msg-meta';
      meta.innerHTML = metaHtml;
      msg.appendChild(meta);
    }
    
    body.appendChild(msg);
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
    var title = item.title || item.name || item.documentName || 'Document';
    var snippet = item.snippet || item.text || item.content || item.answer || '';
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
    
    var container = document.createElement('div');
    container.className = 'waafir-msg waafir-msg-bot';
    
    var header = document.createElement('div');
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

    fetch('/search?' + params.toString(), { 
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
