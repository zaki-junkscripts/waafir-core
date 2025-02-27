// Initialize PDF.js
const pdfjsLib = globalThis.pdfjsLib = window['pdfjs-dist/build/pdf'];

// Set worker source path
pdfjsLib.GlobalWorkerOptions.workerSrc = '/static/pdfjs/build/pdf.worker.mjs';

// Function to load and render PDF
async function loadPDF(url, container) {
    try {
        // Clear container
        while (container.firstChild) {
            container.removeChild(container.firstChild);
        }

        // Create loading message
        const loadingMessage = document.createElement('div');
        loadingMessage.className = 'd-flex align-items-center justify-content-center h-100';
        loadingMessage.innerHTML = '<div class="spinner-border text-primary" role="status"><span class="visually-hidden">Loading...</span></div>';
        container.appendChild(loadingMessage);

        // Load the PDF document
        const loadingTask = pdfjsLib.getDocument(url);
        const pdf = await loadingTask.promise;

        // Remove loading message
        container.removeChild(loadingMessage);

        // Create PDF viewer container
        const viewerContainer = document.createElement('div');
        viewerContainer.className = 'pdf-viewer';
        viewerContainer.style.height = '100%';
        viewerContainer.style.overflow = 'auto';
        container.appendChild(viewerContainer);

        // Function to render a page
        async function renderPage(pageNum) {
            const page = await pdf.getPage(pageNum);
            const scale = 1.5;
            const viewport = page.getViewport({ scale });

            // Create canvas for this page
            const canvas = document.createElement('canvas');
            const context = canvas.getContext('2d');
            canvas.height = viewport.height;
            canvas.width = viewport.width;
            canvas.style.display = 'block';
            canvas.style.marginBottom = '10px';
            viewerContainer.appendChild(canvas);

            // Render PDF page into canvas context
            const renderContext = {
                canvasContext: context,
                viewport: viewport
            };

            await page.render(renderContext);
        }

        // Render all pages
        for (let pageNum = 1; pageNum <= pdf.numPages; pageNum++) {
            await renderPage(pageNum);
        }
    } catch (error) {
        if (error instanceof pdfjsLib.AbortException) {
            console.log('PDF loading aborted.');
        } else {
            console.error('Error loading PDF:', error);
            container.innerHTML = '<div class="d-flex align-items-center justify-content-center h-100"><p class="text-danger">Error loading PDF</p></div>';
        }
    }
}

// Export the loadPDF function
window.loadPDF = loadPDF; 