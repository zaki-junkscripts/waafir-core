document.addEventListener('DOMContentLoaded', function() {
    // Toggle password visibility
    document.querySelector('.input-group-text')?.addEventListener('click', function() {
        const passwordInput = document.getElementById('id_password');
        const icon = this.querySelector('i');
        
        if (passwordInput.type === 'password') {
            passwordInput.type = 'text';
            icon.classList.remove('bx-hide');
            icon.classList.add('bx-show');
        } else {
            passwordInput.type = 'password';
            icon.classList.remove('bx-show');
            icon.classList.add('bx-hide');
        }
    });

    // Handle Google OAuth button loading state
    const googleButton = document.getElementById('google-oauth-button');
    console.log("googleButton");
    if (googleButton) {
        googleButton.addEventListener('click', function(e) {
            console.log("googleButton clicked");
            // Show loader
            const buttonContent = document.getElementById('google-button-content');
            const buttonLoader = document.getElementById('google-button-loader');
            
            if (buttonContent && buttonLoader) {
                buttonContent.classList.add('d-none');
                buttonLoader.classList.remove('d-none');
            }
            
            // Disable button to prevent double clicks
            googleButton.style.pointerEvents = 'none';
            googleButton.style.opacity = '0.7';
        });
    }
});
