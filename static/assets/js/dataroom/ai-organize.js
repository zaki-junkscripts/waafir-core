(function () {
    const trigger = document.getElementById('aiOrganizeButton');
    const modalEl = document.getElementById('aiOrganizeModal');
    // Allow programmatic usage even when there is no trigger button (e.g. landing page)
    if (!modalEl) {
        return;
    }

    const modal = new bootstrap.Modal(modalEl);
    const form = document.getElementById('aiOrganizeForm');
    const runButton = document.getElementById('aiOrganizeRun');
    const alertBox = document.getElementById('aiOrganizeAlert');
    const resultsContainer = document.getElementById('aiOrganizeResults');
    const placeholder = document.getElementById('aiOrganizePlaceholder');
    const scoreLabel = document.getElementById('aiOrganizeScore');
    const scoreBar = document.getElementById('aiOrganizeScoreBar');
    const missingList = document.getElementById('aiOrganizeMissingList');
    const missingCount = document.getElementById('aiOrganizeMissingCount');
    const missingToggle = document.getElementById('aiOrganizeToggleMissing');
    const treeContainer = document.getElementById('aiOrganizeTree');
    const mappingTable = document.querySelector('#aiOrganizeMappingTable tbody');
    const exportJsonBtn = document.getElementById('aiOrganizeExportJson');
    const exportPdfBtn = document.getElementById('aiOrganizeExportPdf');
    const refresherBtn = document.getElementById('aiOrganizeRefresh');
    const renameTable = document.querySelector('#aiOrganizeRenameTable tbody');
    const renameEmpty = document.getElementById('aiOrganizeRenameEmpty');
    const stageInput = document.getElementById('aiOrganizeStageValue');
    const transactionActionsContainer = document.getElementById('aiOrganizeTransactionActions');
    const createTransactionBtn = document.getElementById('aiOrganizeCreateTransaction');

    let latestCacheKey = null;
    let latestFundingType = null;
    let missingListCollapsed = false;
    window.aiOrganizeDocumentMappings = window.aiOrganizeDocumentMappings || [];
    window.aiOrganizeRenameSuggestions = window.aiOrganizeRenameSuggestions || [];

    function showAlert(kind, message) {
        if (!alertBox) {
            return;
        }
        if (!message) {
            alertBox.classList.add('d-none');
            alertBox.textContent = '';
            return;
        }

        const typeClass = kind === 'error' ? 'alert-danger' : kind === 'success' ? 'alert-success' : 'alert-info';
        alertBox.className = `alert ${typeClass}`;
        alertBox.textContent = message;
        alertBox.classList.remove('d-none');
    }

    function setLoading(isLoading) {
        if (!runButton) return;
        const spinner = runButton.querySelector('.spinner-border');
        if (spinner) {
            spinner.classList.toggle('d-none', !isLoading);
        }
        runButton.toggleAttribute('disabled', isLoading);
        if (exportJsonBtn && exportPdfBtn) {
            exportJsonBtn.toggleAttribute('disabled', isLoading || !latestCacheKey);
            exportPdfBtn.toggleAttribute('disabled', isLoading || !latestCacheKey);
        }
    }

    function renderScore(score) {
        const normalized = Math.max(0, Math.min(score || 0, 100));
        scoreLabel.textContent = `${normalized}%`;
        if (scoreBar) {
            scoreBar.style.width = `${normalized}%`;
            scoreBar.classList.remove('bg-danger', 'bg-warning', 'bg-success');
            if (normalized < 60) {
                scoreBar.classList.add('bg-danger');
            } else if (normalized < 85) {
                scoreBar.classList.add('bg-warning');
            } else {
                scoreBar.classList.add('bg-success');
            }
        }
    }

    function renderMissingSections(sections) {
        missingList.innerHTML = '';
        if (!sections || sections.length === 0) {
            missingCount.textContent = 'All sections covered';
            const li = document.createElement('li');
            li.textContent = 'You have coverage for every template leaf.';
            li.classList.add('text-success');
            missingList.appendChild(li);
            return;
        }

        missingCount.textContent = `${sections.length} outstanding`;
        sections.forEach((section) => {
            const li = document.createElement('li');
            li.textContent = section;
            missingList.appendChild(li);
        });
    }

    function renderTree(structure) {
        treeContainer.innerHTML = '';
        if (!structure || typeof structure !== 'object') {
            treeContainer.textContent = 'No template available.';
            return;
        }

        treeContainer.appendChild(buildTreeBranch(structure));
    }

    function buildTreeBranch(node) {
        const ul = document.createElement('ul');
        Object.entries(node).forEach(([key, value]) => {
            const li = document.createElement('li');
            const label = document.createElement('span');
            label.classList.add('ai-organize-folder');
            label.textContent = key;
            li.appendChild(label);

            if (Array.isArray(value)) {
                if (value.length) {
                    const filesUl = document.createElement('ul');
                    value.forEach((fileName) => {
                        const fileLi = document.createElement('li');
                        const fileLabel = document.createElement('span');
                        fileLabel.classList.add('ai-organize-file');
                        fileLabel.textContent = fileName;
                        fileLi.appendChild(fileLabel);
                        filesUl.appendChild(fileLi);
                    });
                    li.appendChild(filesUl);
                }
            } else if (typeof value === 'object' && value !== null) {
                li.appendChild(buildTreeBranch(value));
            }

            ul.appendChild(li);
        });
        return ul;
    }

    function renderMappings(mappings) {
        mappingTable.innerHTML = '';
        if (!mappings || mappings.length === 0) {
            const row = document.createElement('tr');
            const cell = document.createElement('td');
            cell.colSpan = 4;
            cell.textContent = 'No mapping data available.';
            mappingTable.appendChild(row);
            row.appendChild(cell);
            return;
        }

        mappings.forEach((mapping, idx) => {
            const row = document.createElement('tr');
            row.dataset.aiMappingRow = 'true';
            row.dataset.documentId = mapping.document_id || '';
            row.dataset.documentName = mapping.document_name || '';

            const includeCell = document.createElement('td');
            const includeInput = document.createElement('input');
            includeInput.type = 'checkbox';
            includeInput.className = 'form-check-input';
            includeInput.checked = mapping.include !== false;
            includeInput.setAttribute('aria-label', `Include document ${idx + 1}`);
            includeCell.appendChild(includeInput);

            const nameCell = document.createElement('td');
            nameCell.innerHTML = `
                <div class="d-flex flex-column">
                    <span class="text-sm fw-semibold">${mapping.document_name || 'Untitled'}</span>
                    ${mapping.document_id ? `<span class="text-xs text-muted">ID: ${mapping.document_id}</span>` : ''}
                </div>
            `;

            const pathCell = document.createElement('td');
            const pathInput = document.createElement('input');
            pathInput.type = 'text';
            pathInput.className = 'form-control form-control-sm';
            pathInput.value = mapping.suggested_path || '';
            pathInput.placeholder = 'e.g. Financials/Statements';
            pathCell.appendChild(pathInput);

            const displayCell = document.createElement('td');
            const displayInput = document.createElement('input');
            displayInput.type = 'text';
            displayInput.className = 'form-control form-control-sm';
            displayInput.value = mapping.display_name || mapping.suggested_name || mapping.document_name || 'Untitled';
            displayInput.placeholder = 'Display name';
            displayCell.appendChild(displayInput);

            row.appendChild(includeCell);
            row.appendChild(nameCell);
            row.appendChild(pathCell);
            row.appendChild(displayCell);
            mappingTable.appendChild(row);
        });
    }

    function collectMappingsFromTable() {
        const rows = mappingTable ? mappingTable.querySelectorAll('[data-ai-mapping-row]') : [];
        const payload = [];
        rows.forEach((row) => {
            const includeCheckbox = row.querySelector('input[type="checkbox"]');
            const pathInput = row.querySelector('input[type="text"]');
            const displayInput = row.querySelectorAll('input[type="text"]')[1];
            payload.push({
                document_id: row.dataset.documentId || null,
                document_name: row.dataset.documentName || null,
                include: includeCheckbox ? includeCheckbox.checked : true,
                suggested_path: pathInput ? pathInput.value : '',
                display_name: displayInput ? displayInput.value : ''
            });
        });
        return payload;
    }

    function renderRenameSuggestions(suggestions) {
        if (!renameTable || !renameEmpty) {
            return;
        }
        renameTable.innerHTML = '';
        if (!suggestions || suggestions.length === 0) {
            renameEmpty.classList.remove('d-none');
            return;
        }
        renameEmpty.classList.add('d-none');
        suggestions.forEach((suggestion) => {
            const row = document.createElement('tr');
            const currentCell = document.createElement('td');
            currentCell.textContent = suggestion.current_name || suggestion.document_name || 'Untitled';
            const suggestedCell = document.createElement('td');
            suggestedCell.textContent = suggestion.suggested_name || '—';
            const reasonCell = document.createElement('td');
            reasonCell.textContent = suggestion.reason || 'Improves clarity';
            row.appendChild(currentCell);
            row.appendChild(suggestedCell);
            row.appendChild(reasonCell);
            renameTable.appendChild(row);
        });
    }

    function renderResults(payload) {
        placeholder.classList.add('d-none');
        resultsContainer.classList.remove('d-none');
        renderScore(payload.result?.completeness_score || 0);
        renderMissingSections(payload.result?.missing_sections || []);
        renderTree(payload.result?.suggested_structure || {});
        renderMappings(payload.result?.document_mappings || []);
        renderRenameSuggestions(payload.result?.rename_suggestions || []);
        showAlert('success', 'Structure suggestion completed.');
        window.aiOrganizeDocumentMappings = payload.result?.document_mappings || [];
        window.aiOrganizeRenameSuggestions = payload.result?.rename_suggestions || [];
        if (exportJsonBtn && exportPdfBtn) {
            exportJsonBtn.removeAttribute('disabled');
            exportPdfBtn.removeAttribute('disabled');
        }
        
        // Show the create transaction action
        if (transactionActionsContainer) {
            transactionActionsContainer.classList.remove('d-none');
        }
    }

    function fetchSuggestions(formData) {
        setLoading(true);
        showAlert('info', 'Generating structure suggestions. This may take a moment...');
        
        // Store the funding type for later use
        latestFundingType = formData.funding_type;

        return fetch('/dataroom/ai/suggest-structure/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken'),
                'X-Requested-With': 'XMLHttpRequest',
            },
            body: JSON.stringify(formData),
        })
            .then((response) => {
                if (!response.ok) {
                    return response.json().then((data) => {
                        throw new Error(data.error || 'Unable to generate suggestion.');
                    });
                }
                return response.json();
            })
            .then((data) => {
                latestCacheKey = data.cache_key;
                renderResults(data);
                return data;
            })
            .catch((error) => {
                console.error('AI Organise error', error);
                showAlert('error', error.message || 'Unable to generate suggestion.');
                resultsContainer.classList.add('d-none');
                placeholder.classList.remove('d-none');
                latestCacheKey = null;
                latestFundingType = null;
                window.aiOrganizeDocumentMappings = [];
                window.aiOrganizeRenameSuggestions = [];
                if (exportJsonBtn && exportPdfBtn) {
                    exportJsonBtn.setAttribute('disabled', 'disabled');
                    exportPdfBtn.setAttribute('disabled', 'disabled');
                }
                // Hide transaction actions on error
                if (transactionActionsContainer) {
                    transactionActionsContainer.classList.add('d-none');
                }
                throw error;
            })
            .finally(() => {
                setLoading(false);
            });
    }

    function exportResults(format) {
        if (!latestCacheKey) {
            return;
        }
        const url = `/dataroom/ai/export/?format=${format}&cache_key=${encodeURIComponent(latestCacheKey)}`;
        fetch(url, {
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
            },
        })
            .then((response) => {
                if (!response.ok) {
                    return response.json().then((data) => {
                        throw new Error(data.error || 'Unable to export result.');
                    });
                }
                return response.blob();
            })
            .then((blob) => {
                const link = document.createElement('a');
                link.href = URL.createObjectURL(blob);
                link.download = format === 'json' ? 'ai-organize.json' : 'ai-organize.pdf';
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
            })
            .catch((error) => {
                showAlert('error', error.message || 'Export failed.');
            });
    }

    if (trigger) {
        trigger.addEventListener('click', () => {
            modal.show();
        });
    }

    form.addEventListener('submit', (event) => {
        event.preventDefault();
        const stage = stageInput?.value || form.dataset.stage || 'seed';
        const funding = form.querySelector('[name="funding_type"]').value;
        fetchSuggestions({ stage, funding_type: funding });
    });

    exportJsonBtn.addEventListener('click', () => exportResults('json'));
    exportPdfBtn.addEventListener('click', () => exportResults('pdf'));
    if (refresherBtn) {
        refresherBtn.addEventListener('click', () => {
            const stage = stageInput?.value || form.dataset.stage || 'seed';
            const funding = form.querySelector('[name="funding_type"]').value;
            fetchSuggestions({ stage, funding_type: funding, force_refresh: true });
        });
    }

    missingToggle.addEventListener('click', () => {
        missingListCollapsed = !missingListCollapsed;
        missingList.classList.toggle('d-none', missingListCollapsed);
        missingToggle.textContent = missingListCollapsed ? 'Show list' : 'Hide list';
    });

    // Custom accept handler for integration (e.g., AI-first transaction flow)
    let onAcceptHandler = null;

    // Handle "Accept and Create Transaction" button click
    if (createTransactionBtn) {
        createTransactionBtn.addEventListener('click', () => {
            if (!latestCacheKey) {
                showAlert('error', 'Please run AI Organise first to generate suggestions.');
                return;
            }

            // Mark accept flow and close the AI Organize modal
            window.aiOrganizeAccepting = true;
            modal.hide();

            // Prefer a custom accept handler when provided
            if (typeof onAcceptHandler === 'function') {
                onAcceptHandler({
                    cacheKey: latestCacheKey,
                    fundingType: latestFundingType,
                    mappings: collectMappingsFromTable(),
                    renameSuggestions: window.aiOrganizeRenameSuggestions || []
                });
                return;
            }
            
            // Default behavior: open create transaction modal and preset type
            const fundingToTransactionType = {
                'EQUITY': 'EQUITY',
                'CONVERTIBLE_DEBT': 'CONVERTIBLE_DEBT',
                'VENTURE_DEBT': 'VENTURE_DEBT',
                'SENIOR_DEBT': 'SENIOR_DEBT',
                'OTHER': 'OTHER'
            };
            
            const transactionType = fundingToTransactionType[latestFundingType] || 'EQUITY';
            
            // Store the cache key for later use when creating the transaction
            window.aiOrganizeCacheKey = latestCacheKey;
            window.aiOrganizeTransactionType = transactionType;
            
            if (typeof openCreateTransactionModal === 'function') {
                openCreateTransactionModal();
            } else {
                showAlert('error', 'Transaction creation is not available. Please try again later.');
            }
        });
    }

    function startRun(options = {}) {
        const stage = options.stage || stageInput?.value || form.dataset.stage || 'seed';
        const funding = options.funding_type || form.querySelector('[name="funding_type"]').value;
        if (options.showModal !== false) {
            modal.show();
        }
        // If a funding value is provided, sync it to the select for consistency
        if (funding && form.querySelector('[name=\"funding_type\"]')) {
            const select = form.querySelector('[name=\"funding_type\"]');
            select.value = funding;
        }
        return fetchSuggestions({ stage, funding_type: funding })
            .then((data) => {
                if (typeof options.onComplete === 'function') {
                    options.onComplete({
                        cacheKey: latestCacheKey,
                        fundingType: latestFundingType,
                        payload: data
                    });
                }
                return data;
            });
    }

    // When the AI modal hides (dismiss or after accept), handle the create transaction modal
    modalEl.addEventListener('hidden.bs.modal', () => {
        setLoading(false);
        if (window.aiOrganizeAccepting) {
            window.aiOrganizeAccepting = false;
            return;
        }
        if (typeof window.closeCreateTransactionModal === 'function') {
            window.closeCreateTransactionModal();
        }
        window.aiOrganizeAccepting = false;
    });

    window.AIOrganize = {
        rerun: () => form.dispatchEvent(new Event('submit')),
        openModal: () => modal.show(),
        startRun,
        setAcceptHandler: (handler) => { onAcceptHandler = handler; },
        clearAcceptHandler: () => { onAcceptHandler = null; },
        getCacheKey: () => latestCacheKey,
        getFundingType: () => latestFundingType,
    };
})();

