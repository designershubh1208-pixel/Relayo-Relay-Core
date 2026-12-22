# Design System

A professional SaaS design system with a dark, neutral foundation, a blue brand color, and a violet-to-blue gradient signature. Typography uses the native system font stack.

---

## 1. Color

### 1.1 Core palette

| Role | Hex |
|---|---|
| Primary (brand blue) | `#1a40ff` |
| Accent (violet) | `#b57bff` |
| Gradient blue | `#2f5bff` |
| Gradient lilac | `#d9b8ff` |
| Surface | `#111111` |
| Black | `#000000` |
| Deep background (blue-black) | `#05050f` |
| Light background | `#f3f3f3` |
| Mid gray | `#aaaaaa` |
| White | `#ffffff` |

### 1.2 Primary scale

| Step | Hex |
|---|---|
| 50 | `#f0f3fe` |
| 100 | `#e2e7fd` |
| 200 | `#bbc6fb` |
| 300 | `#8599ff` |
| 400 | `#3d5dff` |
| 500 | `#1a40ff` |
| 600 | `#0024d6` |
| 700 | `#001dad` |
| 800 | `#001685` |
| 900 | `#08165e` |
| 950 | `#050e3d` |

### 1.3 Neutral scale

Secondary and Accent share the same gray ramp as Neutral, so one gray scale covers all three.

| Step | Hex |
|---|---|
| 50 | `#f5f5f5` |
| 100 | `#f0f0f0` |
| 200 | `#dbdbdb` |
| 300 | `#c2c2c2` |
| 400 | `#9e9e9e` |
| 500 | `#808080` |
| 600 | `#6b6b6b` |
| 700 | `#575757` |
| 800 | `#424242` |
| 900 | `#333333` |
| 950 | `#212121` |

### 1.4 Status colors

| Status | Hex |
|---|---|
| Success | `#22c55e` |
| Warning | `#f59e0b` |
| Error | `#ef4444` |

### 1.5 Gradients

**Brand 1 (radial glow)**
```css
background:
  radial-gradient(34% 200% at 50% 150%, rgba(181, 123, 255, 0.5), rgba(0, 0, 0, 0) 70%),
  radial-gradient(70% 240% at 50% 170%, rgba(47, 91, 255, 0.55), rgba(0, 0, 0, 0) 75%);
```
Two ellipses of light are centered below the element's bottom edge, a narrow violet one inside a wider blue one. Only their upper edges show, so the glow appears to rise from beneath. It fades to transparent, so it belongs on dark surfaces.

**Brand 2 (diagonal sweep)**
```css
background: linear-gradient(135deg, rgb(217, 184, 255) -10%, rgb(181, 123, 255) 35%, rgb(47, 91, 255) 110%);
```
A 135-degree sweep from lilac to violet to blue.

### 1.6 Contrast notes

| Pair | Approx. ratio | Result |
|---|---|---|
| White on `#1a40ff` | 6.5:1 | Passes AA |
| `#1a40ff` on white | 6.5:1 | Passes AA |
| `#1a40ff` on black | 3.2:1 | Fails for body text. Use `#8599ff` (primary 300) on dark surfaces |
| `#808080` on white | 3.9:1 | Fails for body text. Use `#6b6b6b` or darker |
| `#808080` on black | 5.3:1 | Passes AA |

---

## 2. Typography

### 2.1 Font families

| Role | Stack |
|---|---|
| Sans | `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` |
| Mono | `ui-monospace` |

### 2.2 Weights

- Sans: 400, 500, 600, 700
- Mono: 600

### 2.3 Type scale

| Token | Size | Pixels |
|---|---|---|
| `xs` | 0.75rem | 12px |
| `sm` | 0.875rem | 14px |
| `base` | 1rem | 16px |
| `lg` | 1.125rem | 18px |
| `xl` | 1.25rem | 20px |
| `2xl` | 1.5rem | 24px |
| `3xl` | 1.875rem | 30px |
| `4xl` | 2.25rem | 36px |

---

## 3. Spacing

| Token | Value | Pixels |
|---|---|---|
| `spacing-0` | 0 | 0 |
| `spacing-1` | 0.125rem | 2px |
| `spacing-2` | 0.375rem | 6px |
| `spacing-3` | 0.625rem | 10px |
| `spacing-4` | 1rem | 16px |
| `spacing-8` | 2rem | 32px |
| `spacing-12` | 3rem | 48px |

---

## 4. Border radius

| Token | Value | Pixels |
|---|---|---|
| `radius-none` | 0 | 0 |
| `radius-sm` | 0.3125rem | 5px |
| `radius-md` | 0.875rem | 14px |
| `radius-lg` | 1rem | 16px |
| `radius-xl` | 0.75rem | 12px |
| `radius-2xl` | 1rem | 16px |
| `radius-full` | 9999px | Pill / circle |

---

## 5. Shadows

| Token | Value | Behavior |
|---|---|---|
| `shadow-sm` | `0 10px 15px -3px rgba(0,0,0,0.1), 0 4px 6px -4px rgba(0,0,0,0.1)` | Soft drop shadow |
| `shadow-md` | `inset 0 0 0 1px rgba(255,255,255,0.1)` | Faint light outline |
| `shadow-lg` | `inset 0 0 0 1px rgba(255,255,255,0.25)` | Stronger light outline |
| `shadow-xl` | `inset 0 1px 0 0 rgba(181,123,255,0.45), 0 -8px 24px 0 rgba(0,0,0,0.35)` | Violet top-edge highlight with an upward dark shadow |

On dark surfaces, depth comes from light: thin translucent white rings (`md`, `lg`) and a violet top highlight (`xl`), instead of gray drop shadows.

---

## 6. CSS variables

```css
:root {
  /* Primary */
  --color-primary-50: #f0f3fe;
  --color-primary-100: #e2e7fd;
  --color-primary-200: #bbc6fb;
  --color-primary-300: #8599ff;
  --color-primary-400: #3d5dff;
  --color-primary-500: #1a40ff;
  --color-primary-600: #0024d6;
  --color-primary-700: #001dad;
  --color-primary-800: #001685;
  --color-primary-900: #08165e;
  --color-primary-950: #050e3d;

  /* Neutral */
  --color-neutral-50: #f5f5f5;
  --color-neutral-100: #f0f0f0;
  --color-neutral-200: #dbdbdb;
  --color-neutral-300: #c2c2c2;
  --color-neutral-400: #9e9e9e;
  --color-neutral-500: #808080;
  --color-neutral-600: #6b6b6b;
  --color-neutral-700: #575757;
  --color-neutral-800: #424242;
  --color-neutral-900: #333333;
  --color-neutral-950: #212121;

  /* Accent and surfaces */
  --color-accent: #b57bff;
  --color-accent-light: #d9b8ff;
  --color-gradient-blue: #2f5bff;
  --color-surface: #111111;
  --color-black: #000000;
  --color-bg-deep: #05050f;
  --color-bg-light: #f3f3f3;
  --color-gray-mid: #aaaaaa;

  /* Status */
  --color-success: #22c55e;
  --color-warning: #f59e0b;
  --color-error: #ef4444;

  /* Typography */
  --font-family-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --font-family-mono: ui-monospace;
  --font-size-xs: 0.75rem;
  --font-size-sm: 0.875rem;
  --font-size-base: 1rem;
  --font-size-lg: 1.125rem;
  --font-size-xl: 1.25rem;
  --font-size-2xl: 1.5rem;
  --font-size-3xl: 1.875rem;
  --font-size-4xl: 2.25rem;

  /* Spacing */
  --spacing-0: 0;
  --spacing-1: 0.125rem;
  --spacing-2: 0.375rem;
  --spacing-3: 0.625rem;
  --spacing-4: 1rem;
  --spacing-8: 2rem;
  --spacing-12: 3rem;

  /* Radius */
  --radius-none: 0;
  --radius-sm: 0.3125rem;
  --radius-md: 0.875rem;
  --radius-lg: 1rem;
  --radius-xl: 0.75rem;
  --radius-2xl: 1rem;
  --radius-full: 9999px;

  /* Shadows */
  --shadow-sm: 0 10px 15px -3px rgba(0,0,0,0.1), 0 4px 6px -4px rgba(0,0,0,0.1);
  --shadow-md: inset 0 0 0 1px rgba(255,255,255,0.1);
  --shadow-lg: inset 0 0 0 1px rgba(255,255,255,0.25);
  --shadow-xl: inset 0 1px 0 0 rgba(181,123,255,0.45), 0 -8px 24px 0 rgba(0,0,0,0.35);

  /* Gradients */
  --gradient-brand-1:
    radial-gradient(34% 200% at 50% 150%, rgba(181,123,255,0.5), rgba(0,0,0,0) 70%),
    radial-gradient(70% 240% at 50% 170%, rgba(47,91,255,0.55), rgba(0,0,0,0) 75%);
  --gradient-brand-2:
    linear-gradient(135deg, rgb(217,184,255) -10%, rgb(181,123,255) 35%, rgb(47,91,255) 110%);
}
```
