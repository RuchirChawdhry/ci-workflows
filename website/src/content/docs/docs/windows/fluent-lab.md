---
title: WinUI 3 Documentation Lab
description: Preview a Windows 11 / Fluent 2-inspired Starlight documentation aesthetic for Windows tooling.
---

This is a **live documentation theme experiment** for Windows-oriented utilities. It uses Starlight's normal navigation, search, code blocks and responsive layout, with WinUI 3-inspired colors, typography, panel treatments and selection states.

:::note[Visual prototype, not a native Windows app]
This is a web design inspired by WinUI 3 and Fluent 2. The surfaces below are HTML/CSS examples, not native WinUI controls or actual OS Mica/Acrylic material. The existing ci-workflows homepage has not been restyled.
:::

## The design direction

<div class="winui-preview" aria-label="Windows tooling UI design preview">
  <div class="winui-window" aria-hidden="true">
    <div class="winui-titlebar">
      <div class="winui-titlebar-name"><span class="winui-app-icon">✦</span><span>Windows Toolkit</span></div>
      <div class="winui-caption-buttons"><span>−</span><span>□</span><span>×</span></div>
    </div>
    <div class="winui-app-body">
      <div class="winui-app-nav">
        <span class="winui-app-nav-label">Workspace</span>
        <div class="winui-nav-entry is-selected"><span>▦</span> Overview</div>
        <div class="winui-nav-entry"><span>⌕</span> Search</div>
        <div class="winui-nav-entry"><span>⌘</span> Commands</div>
        <div class="winui-nav-entry"><span>⚙</span> Settings</div>
      </div>
      <div class="winui-app-content">
        <span class="winui-eyebrow">YOUR WORKSPACE</span>
        <h2>Welcome back.</h2>
        <p>One place to find tools, run commands and inspect your system.</p>
        <div class="winui-search-sample"><span>⌕</span> Search commands and tools <kbd>Ctrl K</kbd></div>
        <div class="winui-result">
          <span class="winui-result-icon">⌘</span>
          <div class="winui-result-copy"><strong>PowerShell console</strong><small>Command · Shell tools</small></div>
        </div>
        <div class="winui-result">
          <span class="winui-result-icon">▤</span>
          <div class="winui-result-copy"><strong>File search</strong><small>Utility · System tools</small></div>
        </div>
      </div>
    </div>
  </div>
  <div class="winui-lab-caption">Illustrative Windows utility UI · theme-aware light and dark surfaces</div>
</div>

## Design principles

<div class="winui-principles">
  <div class="winui-principle"><strong>Windows typography</strong><span>Segoe UI Variable with Cascadia Code for command examples. System fallbacks keep text readable everywhere.</span></div>
  <div class="winui-principle"><strong>Calm navigation</strong><span>Low-noise sidebars, compact active-state fills, and blue selection cues.</span></div>
  <div class="winui-principle"><strong>Subtle depth</strong><span>Thin borders, light elevation and translucent site chrome—without loading heavyweight UI frameworks.</span></div>
</div>

## A realistic documentation example

For Windows utilities, readers often need a concise command, an expected result, and implementation notes. The standard Starlight code presentation should remain legible under either theme.

```powershell title="Explore available PowerShell commands"
Get-Command -Module Microsoft.PowerShell.Management |
    Select-Object -First 8 Name, CommandType
```

| Documentation pattern | WinUI-inspired treatment |
| --- | --- |
| Navigation hierarchy | Persistent sidebar with restrained active state |
| Reference API pages | Scannable headings and dense command tables |
| Terminal examples | Monospaced code with restrained borders |
| Notices and warnings | Standard accessible Starlight asides |
| Light and dark appearance | Starlight's built-in theme switcher |

:::tip[Try the real docs]
Browse [PowerShell CI](../../workflows/powershell/), [Scoop](../../workflows/scoop/) or [Astro Pages](../../workflows/astro-pages/) to see how the theme behaves on existing, substantial documentation.
:::

## Scope and evaluation

This experiment changes the **Starlight documentation only**. Search, navigation, theme persistence, and code highlighting remain Starlight features. Evaluate desktop and mobile readability, contrast, focus visibility, and usability in both modes before adopting it in other Windows tool repositories.

The theme is implemented in `website/src/styles/starlight.css` with no additional runtime dependency. You can compare it with the community [Starlight Fluent](https://stefanomerotta.github.io/starlight-theme-fluent/) theme if you later want resizable panels, filtering, and other behavior beyond a CSS design layer.
