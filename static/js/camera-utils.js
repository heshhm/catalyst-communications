/**
 * Shared Camera & Session Utilities for KYC Verification
 * Used by step_1_document.html and step_2_selfie.html
 */

// --- Session Token (extracted from URL) ---
const sessionToken = window.location.pathname.split('/')[3];

// --- Session Storage Helpers ---
function getStorageKey(key) {
    return `kyc_${sessionToken}_${key}`;
}

function clearAllSessionData() {
    try {
        const keysToRemove = [];
        for (let i = 0; i < sessionStorage.length; i++) {
            const key = sessionStorage.key(i);
            if (key && key.startsWith(`kyc_${sessionToken}_`)) {
                keysToRemove.push(key);
            }
        }
        keysToRemove.forEach(key => sessionStorage.removeItem(key));
    } catch (e) {
        console.warn('Could not clear session storage:', e);
    }
}

// --- Session Timeout Management ---
const SESSION_TIMEOUT = 30 * 60 * 1000; // 30 minutes
let sessionTimeoutId = null;

function resetSessionTimeout() {
    clearTimeout(sessionTimeoutId);
    sessionTimeoutId = setTimeout(() => {
        clearAllSessionData();
        console.log('Session data cleared due to timeout');
    }, SESSION_TIMEOUT);
}

// --- Camera Loading UI ---
function showCameraLoading() {
    const loading = document.createElement('div');
    loading.id = 'camera-loading';
    loading.className = 'fixed inset-0 z-[99998] bg-black/80 flex items-center justify-center';
    loading.innerHTML = `
        <div class="text-white text-center">
            <svg class="animate-spin h-10 w-10 mx-auto mb-3" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            <p class="font-medium">Starting camera...</p>
        </div>
    `;
    document.body.appendChild(loading);
}

function hideCameraLoading() {
    const loading = document.getElementById('camera-loading');
    if (loading) loading.remove();
}

// --- Camera Error UI ---
function showCameraError(err, retryCallback) {
    const errorMsg = err.name === 'NotAllowedError'
        ? 'Camera access was denied. Please allow camera access in your browser settings.'
        : 'Unable to access camera. Please ensure your device has a camera and try again.';

    const errorDiv = document.createElement('div');
    errorDiv.id = 'camera-error';
    errorDiv.className = 'fixed inset-0 z-[99999] bg-black/90 flex items-center justify-center p-6';
    errorDiv.innerHTML = `
        <div class="bg-white rounded-2xl p-6 max-w-sm text-center">
            <div class="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
                <svg class="w-8 h-8 text-red-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
            </div>
            <h3 class="text-lg font-bold text-slate-900 mb-2">Camera Access Required</h3>
            <p class="text-sm text-slate-600 mb-6">${errorMsg}</p>
            <div class="space-y-2">
                <button id="camera-error-retry" class="w-full py-3 bg-blue-600 text-white rounded-xl font-medium touch-manipulation">Try Again</button>
                <button id="camera-error-cancel" class="w-full py-3 text-slate-600 touch-manipulation">Cancel</button>
            </div>
        </div>
    `;
    document.body.appendChild(errorDiv);

    // Attach event listeners
    document.getElementById('camera-error-retry').addEventListener('click', () => {
        closeErrorModal();
        if (retryCallback) retryCallback();
    });
    document.getElementById('camera-error-cancel').addEventListener('click', closeErrorModal);
}

function closeErrorModal() {
    const errorDiv = document.getElementById('camera-error');
    if (errorDiv) errorDiv.remove();
}

// --- Keyboard Navigation ---
function setupKeyboardHandlers(cameraModal, imageViewerModal, closeCameraFn, closeImageViewerFn) {
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            if (cameraModal && !cameraModal.classList.contains('hidden')) {
                closeCameraFn();
            } else if (imageViewerModal && !imageViewerModal.classList.contains('hidden')) {
                closeImageViewerFn();
            }
        }
    });
}

// --- Cleanup Event Listeners ---
function setupCleanupListeners(getStream, cameraModal, closeCameraFn) {
    window.addEventListener('pagehide', () => {
        const stream = typeof getStream === 'function' ? getStream() : getStream;
        if (stream) {
            stream.getTracks().forEach(track => track.stop());
        }
        clearTimeout(sessionTimeoutId);
    });

    // Cleanup on tab/browser close if user has been inactive
    window.addEventListener('beforeunload', () => {
        try {
            const lastActivity = sessionStorage.getItem(getStorageKey('last_activity'));
            if (lastActivity) {
                const elapsed = Date.now() - parseInt(lastActivity);
                // If inactive for more than 5 minutes, clear session data
                if (elapsed > 5 * 60 * 1000) {
                    clearAllSessionData();
                }
            }
        } catch (e) {
            console.warn('Error in beforeunload cleanup:', e);
        }
    });

    window.addEventListener('popstate', function(event) {
        if (cameraModal && !cameraModal.classList.contains('hidden')) {
            closeCameraFn();
            history.pushState(null, '', window.location.href);
        }
    });
}

// --- Portal Modals to Body ---
function portalModalsToBody(cameraModal, imageViewerModal) {
    if (cameraModal) document.body.appendChild(cameraModal);
    if (imageViewerModal) document.body.appendChild(imageViewerModal);
}

// --- Camera Flash Effect ---
function showCameraFlash() {
    const flash = document.createElement('div');
    flash.className = 'fixed inset-0 bg-white z-[100000] pointer-events-none';
    flash.style.opacity = '0.9';
    document.body.appendChild(flash);

    setTimeout(() => {
        flash.style.transition = 'opacity 0.2s ease-out';
        flash.style.opacity = '0';
        setTimeout(() => flash.remove(), 200);
    }, 80);

    // Haptic feedback
    if (navigator.vibrate) navigator.vibrate(50);
}

// --- Lock/Unlock Body Scroll ---
let savedScrollY = 0;

function lockBodyScroll() {
    savedScrollY = window.scrollY;
    document.body.style.position = 'fixed';
    document.body.style.top = `-${savedScrollY}px`;
    document.body.style.width = '100%';
    document.body.style.overflow = 'hidden';
}

function unlockBodyScroll() {
    document.body.style.position = '';
    document.body.style.top = '';
    document.body.style.width = '';
    document.body.style.overflow = '';
    window.scrollTo(0, savedScrollY);
}

// --- Close Image Viewer Modal ---
function hideImageViewerModal(imageViewerModal) {
    if (!imageViewerModal) return;
    imageViewerModal.classList.add('hidden');
    imageViewerModal.classList.remove('flex');
    document.body.style.overflow = '';
}

// --- Close Camera Modal ---
function closeCameraModal(stream, cameraModal, options = {}) {
    // Stop all tracks
    if (stream) {
        stream.getTracks().forEach(track => track.stop());
    }

    // Restore body scroll
    unlockBodyScroll();

    // Hide modal
    if (cameraModal) {
        cameraModal.classList.add('hidden');
        cameraModal.classList.remove('flex');
    }

    // Unlock orientation if requested
    if (options.unlockOrientation && screen.orientation && screen.orientation.unlock) {
        try {
            screen.orientation.unlock();
        } catch (e) {
            console.log('Orientation unlock not supported');
        }
    }
}

// --- Delete Button Confirmation Pattern ---
const deleteTimeoutRegistry = {};

function handleDeleteConfirmation(buttonId, onConfirm, timeoutMs = 3000) {
    const deleteBtn = document.getElementById(buttonId);
    if (!deleteBtn) return;

    // Check if already in confirm state
    if (deleteBtn.classList.contains('confirming')) {
        // Actually delete
        clearTimeout(deleteTimeoutRegistry[buttonId]);
        onConfirm();
        resetDeleteButtonUI(deleteBtn);
        return;
    }

    // Enter confirm state
    deleteBtn.classList.add('confirming');
    deleteBtn.innerHTML = `<span class="text-xs font-semibold">Tap Again</span>`;
    deleteBtn.classList.remove('hover:text-red-500', 'hover:bg-red-50');
    deleteBtn.classList.add('bg-red-500', 'text-white');

    // Reset after timeout
    deleteTimeoutRegistry[buttonId] = setTimeout(() => {
        resetDeleteButtonUI(deleteBtn);
    }, timeoutMs);
}

function resetDeleteButtonUI(btn) {
    if (!btn) return;
    const buttonId = btn.id;
    if (deleteTimeoutRegistry[buttonId]) {
        clearTimeout(deleteTimeoutRegistry[buttonId]);
        delete deleteTimeoutRegistry[buttonId];
    }
    btn.classList.remove('confirming', 'bg-red-500', 'text-white');
    btn.classList.add('hover:text-red-500', 'hover:bg-red-50');
    btn.innerHTML = `<svg class="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" /></svg>`;
}
