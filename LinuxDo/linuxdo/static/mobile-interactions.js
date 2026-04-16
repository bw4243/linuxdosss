/**
 * Mobile Interaction Enhancements
 * LinuxDo Monitoring System
 * 
 * Features:
 * - Pull-to-refresh
 * - Infinite scroll with loading indicators
 * - Mobile navigation (hamburger menu / bottom nav)
 * - Input optimizations for mobile
 */

class MobileInteractionManager {
    constructor() {
        this.isMobile = this.detectMobile();
        this.isTouch = 'ontouchstart' in window;
        
        // Pull-to-refresh state
        this.pullToRefresh = {
            enabled: false,
            startY: 0,
            currentY: 0,
            isDragging: false,
            threshold: 80,
            maxPull: 120,
            isRefreshing: false
        };
        
        // Infinite scroll state
        this.infiniteScroll = {
            enabled: true,
            loading: false,
            hasMore: true,
            threshold: 500,
            callback: null
        };
        
        // Mobile navigation state
        this.navigation = {
            isOpen: false,
            type: 'hamburger', // 'hamburger' or 'bottom'
            element: null
        };
        
        // Input optimization state
        this.inputOptimization = {
            activeInput: null,
            originalViewport: null
        };
        
        this.init();
    }
    
    /**
     * Detect if device is mobile
     */
    detectMobile() {
        const userAgent = navigator.userAgent || navigator.vendor || window.opera;
        return /android|webos|iphone|ipad|ipod|blackberry|iemobile|opera mini/i.test(userAgent.toLowerCase()) ||
               window.innerWidth <= 768;
    }
    
    /**
     * Initialize all mobile interactions
     */
    init() {
        if (!this.isMobile && !this.isTouch) {
            console.log('Desktop device detected, skipping mobile interactions');
            return;
        }
        
        console.log('Initializing mobile interactions...');
        
        // Wait for DOM to be ready
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', () => {
                this.setupAll();
            });
        } else {
            this.setupAll();
        }
    }
    
    /**
     * Setup all mobile features
     */
    setupAll() {
        this.setupPullToRefresh();
        this.setupInfiniteScroll();
        this.setupMobileNavigation();
        this.setupInputOptimizations();
        this.setupTouchOptimizations();
        
        console.log('Mobile interactions initialized');
    }
    
    // ============================================
    // PULL-TO-REFRESH
    // ============================================
    
    /**
     * Setup pull-to-refresh functionality
     */
    setupPullToRefresh() {
        // Create pull-to-refresh indicator
        const indicator = document.createElement('div');
        indicator.id = 'pull-to-refresh-indicator';
        indicator.className = 'pull-to-refresh-indicator';
        indicator.innerHTML = `
            <div class="pull-to-refresh-content">
                <div class="pull-to-refresh-spinner"></div>
                <div class="pull-to-refresh-text">下拉刷新</div>
            </div>
        `;
        
        // Insert at the beginning of body
        document.body.insertBefore(indicator, document.body.firstChild);
        
        // Add styles
        this.addPullToRefreshStyles();
        
        // Enable pull-to-refresh
        this.pullToRefresh.enabled = true;
        
        // Setup touch events
        document.addEventListener('touchstart', this.handlePullStart.bind(this), { passive: true });
        document.addEventListener('touchmove', this.handlePullMove.bind(this), { passive: false });
        document.addEventListener('touchend', this.handlePullEnd.bind(this), { passive: true });
    }
    
    /**
     * Handle pull start
     */
    handlePullStart(e) {
        if (!this.pullToRefresh.enabled || this.pullToRefresh.isRefreshing) return;
        
        // Only enable pull-to-refresh when at the top of the page
        if (window.scrollY > 10) return;
        
        this.pullToRefresh.startY = e.touches[0].clientY;
        this.pullToRefresh.isDragging = true;
    }
    
    /**
     * Handle pull move
     */
    handlePullMove(e) {
        if (!this.pullToRefresh.isDragging || this.pullToRefresh.isRefreshing) return;
        
        this.pullToRefresh.currentY = e.touches[0].clientY;
        const pullDistance = this.pullToRefresh.currentY - this.pullToRefresh.startY;
        
        // Only handle downward pulls
        if (pullDistance < 0) return;
        
        // Prevent default scrolling when pulling
        if (window.scrollY === 0 && pullDistance > 0) {
            e.preventDefault();
        }
        
        // Apply resistance to pull
        const resistance = 0.5;
        const adjustedDistance = Math.min(pullDistance * resistance, this.pullToRefresh.maxPull);
        
        // Update indicator
        const indicator = document.getElementById('pull-to-refresh-indicator');
        if (indicator) {
            indicator.style.transform = `translateY(${adjustedDistance}px)`;
            indicator.style.opacity = Math.min(adjustedDistance / this.pullToRefresh.threshold, 1);
            
            const text = indicator.querySelector('.pull-to-refresh-text');
            if (adjustedDistance >= this.pullToRefresh.threshold) {
                text.textContent = '释放刷新';
                indicator.classList.add('ready');
            } else {
                text.textContent = '下拉刷新';
                indicator.classList.remove('ready');
            }
        }
    }
    
    /**
     * Handle pull end
     */
    handlePullEnd(e) {
        if (!this.pullToRefresh.isDragging) return;
        
        this.pullToRefresh.isDragging = false;
        
        const pullDistance = (this.pullToRefresh.currentY - this.pullToRefresh.startY) * 0.5;
        const indicator = document.getElementById('pull-to-refresh-indicator');
        
        if (pullDistance >= this.pullToRefresh.threshold && !this.pullToRefresh.isRefreshing) {
            // Trigger refresh
            this.triggerRefresh();
        } else {
            // Reset indicator
            if (indicator) {
                indicator.style.transform = 'translateY(0)';
                indicator.style.opacity = '0';
                indicator.classList.remove('ready');
            }
        }
        
        this.pullToRefresh.startY = 0;
        this.pullToRefresh.currentY = 0;
    }
    
    /**
     * Trigger refresh action
     */
    async triggerRefresh() {
        this.pullToRefresh.isRefreshing = true;
        
        const indicator = document.getElementById('pull-to-refresh-indicator');
        if (indicator) {
            indicator.style.transform = `translateY(${this.pullToRefresh.threshold}px)`;
            indicator.classList.add('refreshing');
            indicator.querySelector('.pull-to-refresh-text').textContent = '正在刷新...';
        }
        
        try {
            // Call the refresh callback if it exists
            if (window.loadNotifications) {
                await window.loadNotifications(true);
            } else if (window.location.reload) {
                window.location.reload();
            }
            
            // Show success message
            if (window.showToast) {
                window.showToast('刷新成功');
            }
        } catch (error) {
            console.error('Refresh failed:', error);
            if (window.showToast) {
                window.showToast('刷新失败');
            }
        } finally {
            // Reset indicator after a delay
            setTimeout(() => {
                if (indicator) {
                    indicator.style.transform = 'translateY(0)';
                    indicator.style.opacity = '0';
                    indicator.classList.remove('refreshing', 'ready');
                }
                this.pullToRefresh.isRefreshing = false;
            }, 500);
        }
    }
    
    /**
     * Add pull-to-refresh styles
     */
    addPullToRefreshStyles() {
        const style = document.createElement('style');
        style.textContent = `
            .pull-to-refresh-indicator {
                position: fixed;
                top: 0;
                left: 0;
                right: 0;
                height: 80px;
                display: flex;
                align-items: center;
                justify-content: center;
                background: var(--card-bg, #fff);
                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
                transform: translateY(0);
                opacity: 0;
                transition: opacity 0.3s ease;
                z-index: 9999;
                pointer-events: none;
            }
            
            .pull-to-refresh-content {
                display: flex;
                flex-direction: column;
                align-items: center;
                gap: 8px;
            }
            
            .pull-to-refresh-spinner {
                width: 24px;
                height: 24px;
                border: 3px solid rgba(102, 126, 234, 0.2);
                border-top-color: #667eea;
                border-radius: 50%;
                animation: spin 1s linear infinite;
                opacity: 0;
                transition: opacity 0.3s ease;
            }
            
            .pull-to-refresh-indicator.ready .pull-to-refresh-spinner,
            .pull-to-refresh-indicator.refreshing .pull-to-refresh-spinner {
                opacity: 1;
            }
            
            .pull-to-refresh-text {
                font-size: 14px;
                color: var(--text-secondary, #666);
                font-weight: 500;
            }
            
            @keyframes spin {
                to { transform: rotate(360deg); }
            }
        `;
        document.head.appendChild(style);
    }
    
    // ============================================
    // INFINITE SCROLL
    // ============================================
    
    /**
     * Setup infinite scroll
     */
    setupInfiniteScroll() {
        // Create loading indicator
        const indicator = document.createElement('div');
        indicator.id = 'infinite-scroll-indicator';
        indicator.className = 'infinite-scroll-indicator';
        indicator.innerHTML = `
            <div class="infinite-scroll-spinner"></div>
            <div class="infinite-scroll-text">加载更多...</div>
        `;
        indicator.style.display = 'none';
        
        // Append to body
        document.body.appendChild(indicator);
        
        // Add styles
        this.addInfiniteScrollStyles();
        
        // Setup scroll listener
        let scrollTimeout;
        window.addEventListener('scroll', () => {
            clearTimeout(scrollTimeout);
            scrollTimeout = setTimeout(() => {
                this.checkInfiniteScroll();
            }, 100);
        }, { passive: true });
    }
    
    /**
     * Check if should load more content
     */
    checkInfiniteScroll() {
        if (!this.infiniteScroll.enabled || this.infiniteScroll.loading || !this.infiniteScroll.hasMore) {
            return;
        }
        
        const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
        const scrollHeight = document.documentElement.scrollHeight;
        const clientHeight = document.documentElement.clientHeight;
        
        // Check if near bottom
        if (scrollTop + clientHeight >= scrollHeight - this.infiniteScroll.threshold) {
            this.loadMore();
        }
    }
    
    /**
     * Load more content
     */
    async loadMore() {
        if (this.infiniteScroll.loading) return;
        
        this.infiniteScroll.loading = true;
        this.showInfiniteScrollIndicator();
        
        try {
            // Call the load more callback if it exists
            if (window.loadNotifications) {
                await window.loadNotifications(false);
            }
        } catch (error) {
            console.error('Load more failed:', error);
        } finally {
            this.infiniteScroll.loading = false;
            this.hideInfiniteScrollIndicator();
        }
    }
    
    /**
     * Show infinite scroll indicator
     */
    showInfiniteScrollIndicator() {
        const indicator = document.getElementById('infinite-scroll-indicator');
        if (indicator) {
            indicator.style.display = 'flex';
        }
    }
    
    /**
     * Hide infinite scroll indicator
     */
    hideInfiniteScrollIndicator() {
        const indicator = document.getElementById('infinite-scroll-indicator');
        if (indicator) {
            indicator.style.display = 'none';
        }
    }
    
    /**
     * Set infinite scroll has more status
     */
    setHasMore(hasMore) {
        this.infiniteScroll.hasMore = hasMore;
    }
    
    /**
     * Add infinite scroll styles
     */
    addInfiniteScrollStyles() {
        const style = document.createElement('style');
        style.textContent = `
            .infinite-scroll-indicator {
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                padding: 24px;
                gap: 12px;
            }
            
            .infinite-scroll-spinner {
                width: 32px;
                height: 32px;
                border: 3px solid rgba(102, 126, 234, 0.2);
                border-top-color: #667eea;
                border-radius: 50%;
                animation: spin 1s linear infinite;
            }
            
            .infinite-scroll-text {
                font-size: 14px;
                color: var(--text-secondary, #666);
            }
        `;
        document.head.appendChild(style);
    }
    
    // ============================================
    // MOBILE NAVIGATION
    // ============================================
    
    /**
     * Setup mobile navigation
     */
    setupMobileNavigation() {
        // Check if we should use hamburger or bottom nav
        const useBottomNav = window.innerWidth <= 480;
        this.navigation.type = useBottomNav ? 'bottom' : 'hamburger';
        
        if (this.navigation.type === 'hamburger') {
            this.setupHamburgerMenu();
        } else {
            this.setupBottomNav();
        }
    }
    
    /**
     * Setup hamburger menu
     */
    setupHamburgerMenu() {
        // Find or create hamburger button
        let hamburger = document.querySelector('.mobile-menu-toggle');
        
        if (!hamburger) {
            // Create hamburger button
            hamburger = document.createElement('button');
            hamburger.className = 'mobile-menu-toggle';
            hamburger.setAttribute('aria-label', '菜单');
            hamburger.innerHTML = `
                <span class="hamburger-icon">
                    <span></span>
                    <span></span>
                    <span></span>
                </span>
            `;
            
            // Insert into header
            const header = document.querySelector('header, .header');
            if (header) {
                header.insertBefore(hamburger, header.firstChild);
            }
        }
        
        // Add styles
        this.addHamburgerStyles();
        
        // Setup click handler
        hamburger.addEventListener('click', () => {
            this.toggleMobileMenu();
        });
        
        // Find navigation menu
        const navMenu = document.querySelector('.nav-menu, nav');
        if (navMenu) {
            this.navigation.element = navMenu;
            navMenu.classList.add('mobile-nav-menu');
            
            // Close menu when clicking outside
            document.addEventListener('click', (e) => {
                if (this.navigation.isOpen && 
                    !navMenu.contains(e.target) && 
                    !hamburger.contains(e.target)) {
                    this.closeMobileMenu();
                }
            });
            
            // Close menu when clicking a link
            navMenu.querySelectorAll('a').forEach(link => {
                link.addEventListener('click', () => {
                    this.closeMobileMenu();
                });
            });
        }
    }
    
    /**
     * Setup bottom navigation
     */
    setupBottomNav() {
        // Create bottom nav if it doesn't exist
        let bottomNav = document.querySelector('.bottom-nav');
        
        if (!bottomNav) {
            bottomNav = document.createElement('nav');
            bottomNav.className = 'bottom-nav';
            bottomNav.innerHTML = `
                <a href="/" class="bottom-nav-item active">
                    <span class="bottom-nav-icon">🏠</span>
                    <span class="bottom-nav-label">首页</span>
                </a>
                <a href="/dashboard" class="bottom-nav-item">
                    <span class="bottom-nav-icon">📊</span>
                    <span class="bottom-nav-label">统计</span>
                </a>
                <a href="/settings" class="bottom-nav-item">
                    <span class="bottom-nav-icon">⚙️</span>
                    <span class="bottom-nav-label">设置</span>
                </a>
                <a href="/admin" class="bottom-nav-item">
                    <span class="bottom-nav-icon">👤</span>
                    <span class="bottom-nav-label">管理</span>
                </a>
            `;
            
            document.body.appendChild(bottomNav);
        }
        
        // Add styles
        this.addBottomNavStyles();
        
        // Highlight active item based on current path
        this.updateBottomNavActive();
    }
    
    /**
     * Toggle mobile menu
     */
    toggleMobileMenu() {
        if (this.navigation.isOpen) {
            this.closeMobileMenu();
        } else {
            this.openMobileMenu();
        }
    }
    
    /**
     * Open mobile menu
     */
    openMobileMenu() {
        this.navigation.isOpen = true;
        
        const hamburger = document.querySelector('.mobile-menu-toggle');
        const navMenu = this.navigation.element;
        
        if (hamburger) {
            hamburger.classList.add('active');
        }
        
        if (navMenu) {
            navMenu.classList.add('open');
            navMenu.classList.remove('hidden');
        }
        
        // Prevent body scroll
        document.body.style.overflow = 'hidden';
    }
    
    /**
     * Close mobile menu
     */
    closeMobileMenu() {
        this.navigation.isOpen = false;
        
        const hamburger = document.querySelector('.mobile-menu-toggle');
        const navMenu = this.navigation.element;
        
        if (hamburger) {
            hamburger.classList.remove('active');
        }
        
        if (navMenu) {
            navMenu.classList.remove('open');
        }
        
        // Restore body scroll
        document.body.style.overflow = '';
    }
    
    /**
     * Update bottom nav active state
     */
    updateBottomNavActive() {
        const bottomNav = document.querySelector('.bottom-nav');
        if (!bottomNav) return;
        
        const currentPath = window.location.pathname;
        const items = bottomNav.querySelectorAll('.bottom-nav-item');
        
        items.forEach(item => {
            const href = item.getAttribute('href');
            if (href === currentPath || (href !== '/' && currentPath.startsWith(href))) {
                item.classList.add('active');
            } else {
                item.classList.remove('active');
            }
        });
    }
    
    /**
     * Add hamburger menu styles
     */
    addHamburgerStyles() {
        const style = document.createElement('style');
        style.textContent = `
            .mobile-menu-toggle {
                display: none;
                background: none;
                border: none;
                padding: 8px;
                cursor: pointer;
                z-index: 1001;
            }
            
            @media (max-width: 768px) {
                .mobile-menu-toggle {
                    display: block;
                }
            }
            
            .hamburger-icon {
                display: flex;
                flex-direction: column;
                gap: 4px;
                width: 24px;
            }
            
            .hamburger-icon span {
                display: block;
                height: 3px;
                background: var(--text-color, #333);
                border-radius: 2px;
                transition: all 0.3s ease;
            }
            
            .mobile-menu-toggle.active .hamburger-icon span:nth-child(1) {
                transform: rotate(45deg) translateY(7px);
            }
            
            .mobile-menu-toggle.active .hamburger-icon span:nth-child(2) {
                opacity: 0;
            }
            
            .mobile-menu-toggle.active .hamburger-icon span:nth-child(3) {
                transform: rotate(-45deg) translateY(-7px);
            }
            
            @media (max-width: 768px) {
                .mobile-nav-menu {
                    position: fixed;
                    top: 0;
                    left: -100%;
                    width: 80%;
                    max-width: 300px;
                    height: 100vh;
                    background: var(--card-bg, #fff);
                    box-shadow: 2px 0 10px rgba(0, 0, 0, 0.1);
                    transition: left 0.3s ease;
                    z-index: 1000;
                    overflow-y: auto;
                    padding-top: 60px;
                }
                
                .mobile-nav-menu.open {
                    left: 0;
                }
            }
        `;
        document.head.appendChild(style);
    }
    
    /**
     * Add bottom nav styles
     */
    addBottomNavStyles() {
        const style = document.createElement('style');
        style.textContent = `
            .bottom-nav {
                position: fixed;
                bottom: 0;
                left: 0;
                right: 0;
                display: flex;
                background: var(--card-bg, #fff);
                border-top: 1px solid var(--border-color, #e0e0e0);
                box-shadow: 0 -2px 10px rgba(0, 0, 0, 0.1);
                z-index: 1000;
                padding-bottom: env(safe-area-inset-bottom);
            }
            
            .bottom-nav-item {
                flex: 1;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                padding: 8px 4px;
                text-decoration: none;
                color: var(--text-secondary, #666);
                transition: all 0.2s ease;
                min-height: 56px;
            }
            
            .bottom-nav-item.active {
                color: var(--primary-color, #667eea);
            }
            
            .bottom-nav-item:active {
                background: var(--hover-bg, #f5f5f5);
            }
            
            .bottom-nav-icon {
                font-size: 24px;
                margin-bottom: 2px;
            }
            
            .bottom-nav-label {
                font-size: 11px;
                font-weight: 500;
            }
            
            @media (min-width: 481px) {
                .bottom-nav {
                    display: none;
                }
            }
        `;
        document.head.appendChild(style);
    }
    
    // ============================================
    // INPUT OPTIMIZATIONS
    // ============================================
    
    /**
     * Setup input optimizations for mobile
     */
    setupInputOptimizations() {
        // Prevent zoom on input focus (iOS)
        this.preventInputZoom();
        
        // Optimize keyboard handling
        this.optimizeKeyboard();
        
        // Add input helpers
        this.addInputHelpers();
    }
    
    /**
     * Prevent zoom on input focus (iOS)
     */
    preventInputZoom() {
        // Store original viewport
        const viewport = document.querySelector('meta[name="viewport"]');
        if (viewport) {
            this.inputOptimization.originalViewport = viewport.getAttribute('content');
        }
        
        // Listen for input focus
        document.addEventListener('focusin', (e) => {
            if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') {
                this.inputOptimization.activeInput = e.target;
                
                // Ensure font size is at least 16px to prevent zoom
                const fontSize = window.getComputedStyle(e.target).fontSize;
                if (parseInt(fontSize) < 16) {
                    e.target.style.fontSize = '16px';
                }
            }
        });
        
        document.addEventListener('focusout', (e) => {
            if (e.target === this.inputOptimization.activeInput) {
                this.inputOptimization.activeInput = null;
            }
        });
    }
    
    /**
     * Optimize keyboard handling
     */
    optimizeKeyboard() {
        // Scroll input into view when keyboard appears
        document.addEventListener('focusin', (e) => {
            if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') {
                setTimeout(() => {
                    e.target.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }, 300);
            }
        });
        
        // Handle Enter key on search inputs
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && e.target.type === 'search') {
                e.target.blur(); // Hide keyboard
            }
        });
    }
    
    /**
     * Add input helpers (clear button, etc.)
     */
    addInputHelpers() {
        const style = document.createElement('style');
        style.textContent = `
            .input-wrapper {
                position: relative;
            }
            
            .input-clear-btn {
                position: absolute;
                right: 8px;
                top: 50%;
                transform: translateY(-50%);
                background: var(--text-secondary, #999);
                color: white;
                border: none;
                border-radius: 50%;
                width: 20px;
                height: 20px;
                font-size: 12px;
                cursor: pointer;
                display: none;
                align-items: center;
                justify-content: center;
                padding: 0;
            }
            
            .input-wrapper input:not(:placeholder-shown) ~ .input-clear-btn {
                display: flex;
            }
            
            @media (max-width: 768px) {
                input, textarea, select {
                    font-size: 16px !important; /* Prevent zoom on iOS */
                }
            }
        `;
        document.head.appendChild(style);
    }
    
    // ============================================
    // TOUCH OPTIMIZATIONS
    // ============================================
    
    /**
     * Setup touch optimizations
     */
    setupTouchOptimizations() {
        // Add touch feedback to buttons
        this.addTouchFeedback();
        
        // Optimize scrolling
        this.optimizeScrolling();
        
        // Add swipe gestures
        this.setupSwipeGestures();
    }
    
    /**
     * Add touch feedback to interactive elements
     */
    addTouchFeedback() {
        const style = document.createElement('style');
        style.textContent = `
            @media (hover: none) and (pointer: coarse) {
                button:active,
                .btn:active,
                a:active {
                    opacity: 0.7;
                    transform: scale(0.98);
                }
                
                .notification-card:active {
                    transform: scale(0.98);
                }
            }
        `;
        document.head.appendChild(style);
    }
    
    /**
     * Optimize scrolling performance
     */
    optimizeScrolling() {
        // Enable momentum scrolling on iOS
        document.body.style.webkitOverflowScrolling = 'touch';
        
        // Optimize scroll containers
        const scrollContainers = document.querySelectorAll('.scroll-container, .notifications-list');
        scrollContainers.forEach(container => {
            container.style.webkitOverflowScrolling = 'touch';
        });
    }
    
    /**
     * Setup swipe gestures
     */
    setupSwipeGestures() {
        let touchStartX = 0;
        let touchStartY = 0;
        let touchEndX = 0;
        let touchEndY = 0;
        
        document.addEventListener('touchstart', (e) => {
            touchStartX = e.changedTouches[0].screenX;
            touchStartY = e.changedTouches[0].screenY;
        }, { passive: true });
        
        document.addEventListener('touchend', (e) => {
            touchEndX = e.changedTouches[0].screenX;
            touchEndY = e.changedTouches[0].screenY;
            this.handleSwipe(touchStartX, touchStartY, touchEndX, touchEndY);
        }, { passive: true });
    }
    
    /**
     * Handle swipe gesture
     */
    handleSwipe(startX, startY, endX, endY) {
        const deltaX = endX - startX;
        const deltaY = endY - startY;
        const minSwipeDistance = 50;
        
        // Horizontal swipe
        if (Math.abs(deltaX) > Math.abs(deltaY) && Math.abs(deltaX) > minSwipeDistance) {
            if (deltaX > 0) {
                // Swipe right - open menu
                if (!this.navigation.isOpen && startX < 50) {
                    this.openMobileMenu();
                }
            } else {
                // Swipe left - close menu
                if (this.navigation.isOpen) {
                    this.closeMobileMenu();
                }
            }
        }
    }
}

// Create global instance
window.mobileInteractions = new MobileInteractionManager();

// Export for use in other scripts
if (typeof module !== 'undefined' && module.exports) {
    module.exports = MobileInteractionManager;
}
