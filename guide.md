# Invisible Google Translate — Drop-In Guide

> **What this does:** Adds a language toggle button (e.g. EN ↔ FR) to your site that translates the page using Google Translate **without** showing any Google UI — no top banner, no popup tooltips, no "Original text" highlights, no Google branding. The user's language preference persists across page navigations via `sessionStorage`.

---

## Architecture Overview

There are **4 pieces** that work together. You need **all of them**.

```
┌─────────────────────────────────────────────────────────┐
│ 1. Hidden Widget Container  (HTML)                      │
│ 2. Google Translate SDK + Init Callback  (JS)           │
│ 3. Toggle Button + Language Logic  (JS)                 │
│ 4. CSS to hide ALL Google-injected UI  (CSS)            │
└─────────────────────────────────────────────────────────┘
```

---

## Piece 1 — Hidden Widget Container

Google Translate needs a DOM element to mount its hidden `<select>` dropdown into. Place this **anywhere** in your `<body>` — it will be invisible.

```html
<div id="google_translate_element" class="hidden"></div>
```

> **Why it matters:** Without this element, the SDK has nowhere to inject its `<select>` (the `.goog-te-combo` element). The `class="hidden"` (or `display:none` in CSS) ensures it's never visible. The CSS in Piece 4 also force-hides it.

---

## Piece 2 — Google Translate SDK + Init Callback

Load the SDK and configure it. The callback name (`googleTranslateElementInit`) is passed as the `cb` query param — **they must match exactly**.

```html
<script type="text/javascript">
    function googleTranslateElementInit() {
        new google.translate.TranslateElement({
            pageLanguage: 'en',           // Your site's default language
            includedLanguages: 'en,fr',   // Comma-separated ISO codes (add more as needed: 'en,fr,es,ar')
            autoDisplay: false            // CRITICAL: prevents Google from showing its own UI
        }, 'google_translate_element');    // Must match the container ID from Piece 1

        // After SDK initializes, restore the user's saved preference
        checkSessionAndApply();
    }
</script>

<!-- Load the SDK. The ?cb= value MUST match the function name above -->
<script type="text/javascript"
        src="//translate.google.com/translate_a/element.js?cb=googleTranslateElementInit">
</script>
```

### Configuration options

| Option               | Value         | Purpose                                                      |
|----------------------|---------------|--------------------------------------------------------------|
| `pageLanguage`       | `'en'`        | The language your HTML is written in                         |
| `includedLanguages`  | `'en,fr'`     | Which languages to support (comma-separated ISO 639-1 codes) |
| `autoDisplay`        | `false`       | Prevents Google from auto-showing its translation bar        |

---

## Piece 3 — Toggle Button + Language Logic

### 3a. The Toggle Button (HTML)

Place this button wherever you want in your navbar/header:

```html
<button id="lang-toggle-btn"
        onclick="toggleLanguage()"
        style="width: 36px; height: 36px; display: flex; align-items: center;
               justify-content: center; padding: 4px; font-size: 14px;
               font-weight: 700; cursor: pointer; border: 1px solid transparent;
               border-radius: 8px; background: none; transition: all 0.2s;">
    FR
</button>
```

> **Button text logic:** The button shows the language you'll switch **to**, not the current language. If the page is in English, the button says "FR". If the page is in French, the button says "EN".

### 3b. The JavaScript Logic

```html
<script>
    /**
     * toggleLanguage()
     * Called by the toggle button. Reads current language from sessionStorage,
     * flips it, and applies the change.
     */
    function toggleLanguage() {
        // 1. Get current stored language or default to 'en'
        let currentLang = sessionStorage.getItem('translation_lang') || 'en';

        // 2. Determine target language (flip it)
        let targetLang = (currentLang === 'en') ? 'fr' : 'en';

        // 3. Apply the language change
        applyLanguage(targetLang);
    }

    /**
     * applyLanguage(lang)
     * Programmatically sets the Google Translate hidden <select> element
     * to the desired language and dispatches a 'change' event to trigger translation.
     * Also saves the preference to sessionStorage and updates the button text.
     *
     * @param {string} lang - ISO 639-1 language code (e.g. 'en', 'fr', 'es')
     */
    function applyLanguage(lang) {
        // Google Translate injects a <select> with class "goog-te-combo"
        const googleSelect = document.querySelector(".goog-te-combo");
        const btn = document.getElementById('lang-toggle-btn');

        if (googleSelect) {
            // Change the value and fire a change event to trigger translation
            googleSelect.value = lang;
            googleSelect.dispatchEvent(new Event("change"));

            // Persist the choice across page navigations
            sessionStorage.setItem('translation_lang', lang);

            // Update button text to show the OPPOSITE language (what you can switch to)
            if (btn) {
                btn.innerText = (lang === 'en') ? 'FR' : 'EN';
            }
        }
    }

    /**
     * checkSessionAndApply()
     * Called after the Google Translate SDK initializes.
     * Uses a polling interval because Google takes a moment to inject
     * its <select> element into the DOM.
     * If the user previously chose a non-default language, it re-applies it.
     */
    function checkSessionAndApply() {
        let attempts = 0;
        const interval = setInterval(() => {
            const googleSelect = document.querySelector(".goog-te-combo");
            if (googleSelect) {
                clearInterval(interval);

                // Get saved preference
                const savedLang = sessionStorage.getItem('translation_lang');
                const btn = document.getElementById('lang-toggle-btn');

                if (savedLang === 'fr') {
                    // Re-apply the saved language
                    applyLanguage('fr');
                } else {
                    // Page loads in English by default, just fix button text
                    if (btn) btn.innerText = 'FR';
                }
            }

            // Safety: stop trying after 5 seconds (50 attempts × 100ms)
            attempts++;
            if (attempts > 50) clearInterval(interval);
        }, 100);  // Poll every 100ms
    }
</script>
```

### How session persistence works

```
Page Load → googleTranslateElementInit() fires
         → checkSessionAndApply() starts polling for .goog-te-combo
         → Found? Read sessionStorage('translation_lang')
            → 'fr' → call applyLanguage('fr') → page translates instantly
            → 'en' or null → do nothing, just fix button text

User clicks button → toggleLanguage()
                   → reads sessionStorage, flips language
                   → applyLanguage(newLang)
                   → sets <select> value, dispatches change event
                   → saves to sessionStorage
                   → updates button text
```

---

## Piece 4 — CSS to Hide ALL Google-Injected UI

This is the **critical** piece. Without this, Google Translate injects a top banner bar, hover tooltips, text highlights, and a branding gadget. These CSS rules kill **all of them**.

```css
/* ============================================================
   GOOGLE TRANSLATE — HIDE ALL INJECTED UI
   Copy this entire block into your stylesheet or a <style> tag.
   Every rule uses !important to override Google's inline styles.
   ============================================================ */

/* 1. Force body back to top position.
      Google Translate adds `top: 40px` inline to push the page
      down and make room for its banner. This overrides that. */
body {
    top: 0 !important;
    position: static !important;
}

/* 2. Hide the top banner iframe.
      Google injects an iframe at the top of the page with
      "Translate" / "Show original" controls. Target by both
      class name variations (they change across versions). */
.goog-te-banner-frame.skiptranslate {
    display: none !important;
}

iframe.VIpgJd-ZVi9od-ORHb-OEVmcd,
iframe.skiptranslate,
.goog-te-banner-frame {
    display: none !important;
    visibility: hidden !important;
    height: 0 !important;
    width: 0 !important;
}

/* 3. Hide the widget container we created (belt and suspenders) */
#google_translate_element {
    display: none !important;
}

/* 4. Hide the hover tooltip popup.
      When you hover over translated text, Google shows a popup
      with the original text. These selectors target that popup
      across different Google Translate versions. */
.goog-tooltip {
    display: none !important;
}
.goog-tooltip:hover {
    display: none !important;
}
#goog-gt-tt,
.VIpgJd-yAWNEb-L7lbkb {
    display: none !important;
    visibility: hidden !important;
    pointer-events: none !important;
}

/* 5. Remove the "Original text" highlight.
      Google highlights translated text with a background color
      and border on hover. This makes it transparent/invisible. */
.goog-text-highlight {
    background: transparent !important;
    background-color: transparent !important;
    box-shadow: none !important;
    border: none !important;
}

/* 6. Hide the Google branding / gadget area.
      This is the "Powered by Google Translate" widget that
      gets injected into the container element. */
.goog-te-gadget {
    display: none !important;
}
```

### What each rule defeats

| Google Injects...                         | CSS Rule                                         |
|-------------------------------------------|--------------------------------------------------|
| `body { top: 40px }` (pushes page down)   | `body { top: 0 !important; position: static }` |
| Top banner iframe ("Show Original")       | `.goog-te-banner-frame`, `iframe.skiptranslate`  |
| Hover tooltip with original text          | `#goog-gt-tt`, `.VIpgJd-yAWNEb-L7lbkb`          |
| Text highlight on translated content      | `.goog-text-highlight`                            |
| "Powered by Google" branding              | `.goog-te-gadget`                                |
| The hidden widget `<div>` itself          | `#google_translate_element`                       |

---

## Quick-Start: Minimal Full Example

Drop this into any HTML file and it just works:

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>My Page</title>

    <!-- PIECE 4: CSS to hide Google UI -->
    <style>
        body {
            top: 0 !important;
            position: static !important;
        }
        .goog-te-banner-frame.skiptranslate { display: none !important; }
        iframe.VIpgJd-ZVi9od-ORHb-OEVmcd,
        iframe.skiptranslate,
        .goog-te-banner-frame {
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
            width: 0 !important;
        }
        #google_translate_element { display: none !important; }
        .goog-tooltip { display: none !important; }
        .goog-tooltip:hover { display: none !important; }
        #goog-gt-tt,
        .VIpgJd-yAWNEb-L7lbkb {
            display: none !important;
            visibility: hidden !important;
            pointer-events: none !important;
        }
        .goog-text-highlight {
            background: transparent !important;
            background-color: transparent !important;
            box-shadow: none !important;
            border: none !important;
        }
        .goog-te-gadget { display: none !important; }
    </style>
</head>
<body>

    <!-- Your page content here -->
    <nav>
        <!-- PIECE 3a: Toggle Button -->
        <button id="lang-toggle-btn" onclick="toggleLanguage()"
                style="padding: 8px 12px; font-weight: bold; cursor: pointer;">
            FR
        </button>
    </nav>

    <main>
        <h1>Hello World</h1>
        <p>This text will be translated invisibly.</p>
    </main>

    <!-- PIECE 1: Hidden container for Google's widget -->
    <div id="google_translate_element" class="hidden"></div>

    <!-- PIECE 2: SDK Init -->
    <script type="text/javascript">
        function googleTranslateElementInit() {
            new google.translate.TranslateElement({
                pageLanguage: 'en',
                includedLanguages: 'en,fr',
                autoDisplay: false
            }, 'google_translate_element');
            checkSessionAndApply();
        }
    </script>
    <script type="text/javascript"
            src="//translate.google.com/translate_a/element.js?cb=googleTranslateElementInit">
    </script>

    <!-- PIECE 3b: Language logic -->
    <script>
        function toggleLanguage() {
            let currentLang = sessionStorage.getItem('translation_lang') || 'en';
            let targetLang = (currentLang === 'en') ? 'fr' : 'en';
            applyLanguage(targetLang);
        }

        function applyLanguage(lang) {
            const googleSelect = document.querySelector(".goog-te-combo");
            const btn = document.getElementById('lang-toggle-btn');
            if (googleSelect) {
                googleSelect.value = lang;
                googleSelect.dispatchEvent(new Event("change"));
                sessionStorage.setItem('translation_lang', lang);
                if (btn) {
                    btn.innerText = (lang === 'en') ? 'FR' : 'EN';
                }
            }
        }

        function checkSessionAndApply() {
            let attempts = 0;
            const interval = setInterval(() => {
                const googleSelect = document.querySelector(".goog-te-combo");
                if (googleSelect) {
                    clearInterval(interval);
                    const savedLang = sessionStorage.getItem('translation_lang');
                    const btn = document.getElementById('lang-toggle-btn');
                    if (savedLang && savedLang !== 'en') {
                        applyLanguage(savedLang);
                    } else {
                        if (btn) btn.innerText = 'FR';
                    }
                }
                attempts++;
                if (attempts > 50) clearInterval(interval);
            }, 100);
        }
    </script>

</body>
</html>
```

---

## Adapting for More Languages

To support more than 2 languages, change the toggle button into a dropdown and update `applyLanguage`:

1. Add more codes to `includedLanguages`:
   ```js
   includedLanguages: 'en,fr,es,ar,de'
   ```

2. Replace the toggle button with a `<select>`:
   ```html
   <select id="lang-toggle-btn" onchange="applyLanguage(this.value)">
       <option value="en">English</option>
       <option value="fr">Français</option>
       <option value="es">Español</option>
       <option value="ar">العربية</option>
   </select>
   ```

3. Update `checkSessionAndApply` to set the `<select>` value:
   ```js
   if (savedLang) {
       applyLanguage(savedLang);
       document.getElementById('lang-toggle-btn').value = savedLang;
   }
   ```

---

## Gotchas & Notes

| Issue | Explanation |
|---|---|
| **HTTPS required** | The Google Translate SDK will not load on `file://` or plain `http://` in some browsers. Serve over HTTPS or localhost. |
| **`sessionStorage` vs `localStorage`** | `sessionStorage` resets when the tab closes. Use `localStorage` if you want the preference to persist across browser sessions. |
| **Google changes class names** | The CSS targets known class names as of 2025. If Google updates their classes, inspect the injected iframe and update the selectors. The CSS in Piece 4 targets multiple known variants as a safety net. |
| **Polling timeout** | The `checkSessionAndApply` function polls for up to 5 seconds (50 × 100ms). On very slow connections you may need to increase this. |
| **`autoDisplay: false`** | This is **critical**. Without it, Google shows its own language bar regardless of your CSS. |
| **`body { top: 0 !important }`** | Google injects `top: 40px` as an inline style on `<body>` to make room for its banner. This override is essential or your entire layout shifts down 40px. |
