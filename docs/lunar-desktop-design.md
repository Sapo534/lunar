# Lunar desktop scenes design

Status: design approved for the first prototype; not implemented.

This document defines the visual system and architecture for desktop
compositions in Lunar. The reference analysis in
`Lunar-end4-design-review.md` at the repository root is research input, not an
implementation specification. Lunar keeps its own identity, MIT licensing and
existing settings workflow.

## Agreed direction

| Decision | Choice |
| --- | --- |
| Typography | Monospace for clocks, figures, metrics and telemetry; sans serif for headings, descriptions, menus and long text |
| Color | Current Custom palette is the base for Lunar's signature theme; components use semantic tokens, never fixed colors |
| Wallpaper owner | Hyprpaper remains the only owner in the first version; define a backend contract for a later Lunar renderer |
| First compositions | Classic and Penumbra first; Observatory and Orbit follow after the base layer and switching are reliable |

Theme, wallpaper, composition and presets remain independent. Changing a
composition must not implicitly change the user's theme, wallpaper, display
configuration or system settings.

## Design system

### Typography

Use two font families with clear responsibilities:

| Role | Family | Examples | Starting sizes |
| --- | --- | --- | --- |
| `figure` | Monospace | Clock, percentages, temperatures, counters, graph labels | 24–84 px, tabular digits where supported |
| `interface` | Sans serif | Headings, menu items, settings descriptions, notifications | 12–18 px |
| `label` | Monospace or interface, chosen per surface | Workspace labels, compact metadata | Minimum 12 px for meaningful text |

Rules:

- Keep numeric columns and clock digits stable with tabular figures or fixed
  slots. Check `09:59 → 10:00` and localized dates.
- Do not use monospace for long explanatory text. Do not use sans serif for
  telemetry where alignment matters.
- Verify Cyrillic glyphs and long Russian labels at 150% text size.
- Replace the current fixed 9 px meaningful labels as components migrate.
  Decorative metadata may remain smaller only when nonessential.

### Color tokens

The component API uses semantic tokens. A palette supplies base values;
components must not embed raw hex colors.

Required core tokens:

| Token | Purpose | Legacy palette alias |
| --- | --- | --- |
| `surface` | Window and shell canvas | `background` |
| `surface-raised` | Cards, menus and popups | `surface` |
| `surface-variant` | Controls, nested groups and secondary fills | `control` |
| `text-primary` | Primary text and icons | `text` |
| `text-secondary` | Metadata and secondary text | `muted` |
| `accent` | Selection and primary action | `accent` |
| `on-accent` | Content on accent fills | Computed contrast color |
| `border` | Dividers and outlines | `border` |
| `shadow` | Elevation shadow color | Derived from `surface` and alpha |
| `focus` | Keyboard focus indicator | Derived from `accent` with contrast guard |
| `success`, `warning`, `error` | Status roles with icon or text, not color alone | Existing status roles |

Current `Theme.qml` roles stay as compatibility aliases until all consumers
migrate. Existing profiles, `theme.json` and Custom palettes keep working.

Additional rules:

- `accentText` must choose the candidate with the highest actual contrast,
  not a fixed luminance threshold. Verify dark and light text rather than
  assuming one passes. For example, `#767676` fails 4.5:1 with `#101010`
  but passes with light text.
- Ordinary text targets at least 4.5:1; large text and significant controls
  target at least 3:1. Check the final rendered pair, including alpha.
- Status must remain readable without color: include a glyph, label or shape.
- Local wallpaper overlays use separate tokens such as `on-wallpaper` and
  `wallpaper-scrim`. They are calculated per output and never replace global
  palette roles.
- Never interpolate unrelated foreground and background colors through
  low-contrast midpoints. Cross-fade or switch the protected pair together.

The signature dark base starts from the existing Custom palette
(`#151522`, `#1d1d30`, `#292940`, `#f0efff`, `#abaac9`, `#b6a2ff`). Neutral
Dark and Light themes remain available and unfrozen.

### Geometry and density

Use a 4 px base step. Starting spacing: 4, 8, 12, 16, 20, 24, 32.

| Element | Starting radius |
| --- | ---: |
| Small inline element | 5–6 |
| Panel button | 8 |
| Button or field | 10–12 |
| Nested group | 12–14 |
| Popup | 16 |
| Desktop card | 18–20 |
| Decorated surface | At most 24 |
| Capsule | By semantic use only |

Two density profiles may be offered later: `compact` and `comfortable`.
Do not expose every radius as an individual setting in the first version.
Derive inner radii from the outer radius and padding so nested edges agree.

### Motion

Motion is centralized in a Lunar policy; it is independent of the existing
Hyprland animation editor. Modes:

| Mode | Behavior |
| --- | --- |
| `off` | Immediate state changes |
| `reduced` | Short fades only, no travel, stripes, springs or parallax |
| `standard` | Default local movement and fades |
| `expressive` | Scene transitions and optional decorative wallpaper effects |

Starting durations: hover 80–110 ms, press 50–80 ms, switch 140–180 ms,
popup 160–220 ms, local widget move 220–300 ms, full scene switch 360–480 ms.
Calibrate against real displays.

Rules:

- Duration starts after required resources are ready, not when a click is
  accepted. Show immediate button feedback.
- Interpolate nearby movement. Use fade for long distances and changes of
  representation, such as digital to analog clock faces.
- Stable controls do not move during a scene transition. Do not stretch
  entire text blocks while resizing cards.
- Input targets must match the completed visual state; hidden delegates
  must not accept input.
- Reduced motion overrides scene presets. Hyprland and QML must not animate
  the same surface property twice; assign each surface one animation owner.

## Domain model

| Entity | Responsibility |
| --- | --- |
| Theme | Semantic color, geometry and type values |
| Wallpaper | Source image, output fit and optional crop preferences |
| Composition | Widget groups, variants, anchors and local overrides |
| Widget | Stable instance ID, registered type and options |
| Scene | A named composition with optional appearance or wallpaper references |
| Preset | A saved set of values with an explicit application scope |
| Preferences | Personal settings such as language, time format, accessibility and device behavior |
| Session | Live data and UI state owned by long-running services |

A scene is not a QML file and cannot contain executable code or commands.
Imported scenes reference registered widget types and local assets only.
Unknown required widget types block application; unknown optional ones are
reported before application with a fallback.

Scene changes default to composition only. The UI may offer independent
scopes: composition, wallpaper, palette and panel. Display modes, HDR,
cursor, language, network/VPN, security and hardware rules are never part
of a scene.

### Starting scene document

This is an illustrative contract, not a shipped file:

```json
{
  "format": "lunar-scene",
  "version": 1,
  "id": "lunar.penumbra",
  "name": "Penumbra",
  "composition": "default",
  "wallpaper": null,
  "appearance": null
}
```

User-created library data belongs in `$XDG_DATA_HOME/lunar/`. Small active
settings remain in `$XDG_CONFIG_HOME/lunar/settings.json`; generated
thumbnails and palette results belong in `$XDG_CACHE_HOME/lunar/`. Built-in
names are translated through `I18n.t`; user names are data and are preserved.

## Composition model

Work in logical coordinates for each output. Subtract panel reservation and
safe areas once. Use `ShellScreen` geometry and `devicePixelRatio` for
physical pixel alignment; round shared cell edges so fractional scales do
not accumulate gaps.

Each output owns a context containing its wallpaper assignment and
composition overrides. Services are global singletons, never per-output
copies. Use a stable output key (connector plus available hardware identity)
rather than array position. Unknown outputs get a safe minimal layout;
disconnecting an output does not erase its saved composition.

Layout elements:

- Groups anchored to corners, sides, center or relative fractional positions.
- A modular grid inside groups. Starting cell size 132 × 116 logical units
  with a 12 px gap is a design starting point, not a fixed screen template.
- Hard constraints: output bounds, panel reservation, active controls and
  user-forbidden areas.
- Soft constraints: artwork protected area, local contrast, alignment and
  desired proximity to an edge.
- When space is short, reduce padding, use compact variants, change group
  orientation, then hide optional content. Never silently overwrite a saved
  layout.

Widgets have stable `id` and `type` values and a registered `variant`. When
a widget moves between layouts on the same output, preserve its instance and
state where possible. Preserve user-facing service state even if a visual
representation must be recreated.

A widget registry declares allowed types, variants, minimum sizes, required
services and behavior when data is missing. Existing panel widgets keep
their current nine-key order contract; desktop widgets use the new registry
instead of extending that list prematurely.

Shared services extracted before the desktop layer include media selection,
track metadata, playback state and cover handling, plus reusable clock,
calendar and telemetry-source models. One source updates all views; no
widget starts its own polling duplicate.

## WallpaperBackend

Define a backend contract so compositions never call hyprpaper directly.
Only one backend may own wallpaper drawing at a time.

Conceptual contract properties and operations:

| Member | Meaning |
| --- | --- |
| `id`, `available`, `capabilities` | Backend identity and supported features |
| `assignments` | Current saved assignment per output or fallback |
| `prepare(request)` | Validate and resolve an asynchronous activation token |
| `activate(token)` | Apply a prepared assignment and report per-output status |
| `cancel(token)` | Discard prepared work without changing the desktop |
| `state` / signals | Distinguish saved, active, partial and failed states |

`capabilities` must be explicit: per-output assignment, cover/contain/tile
and crop/focus support are separate. A composition cannot rely on an
unsupported capability. If future `focus` or protected-rectangle data is
stored, it is a layout and analysis hint only until a backend can render it.

First implementation: `HyprpaperBackend` reuses `scripts/personalization.py`
and the generated `lunar/hyprpaper.conf`. It never launches or replaces
Hyprpaper and keeps runtime updates through `hyprctl hyprpaper wallpaper`.

Activation must not silently report success when a monitor update fails.
Keep saved preferences, active runtime state and per-output errors separate.
Retrying an unchanged saved assignment must still be able to reconcile a
failed active state. Removing an assignment, missing files and unavailable
IPC need explicit results. A later `LunarRendererBackend` is an alternative
owner selected deliberately, not a second background process running beside
Hyprpaper.

## Preview, activation and persistence

Reuse the existing two-process model: the shell owns panels and surfaces;
Lunar Settings owns the draft UI; `PreviewClient`/`PreviewServer` and the
Unix socket connect them; `scripts/lunar_apply.py` validates and writes.

Extend the protocol rather than replacing it:

- `revision`: confirmed saved configuration version.
- `requestId`: unique command identifier for idempotency and replies.
- `generation`: latest asynchronous preparation; stale results may fill a
  bounded cache but cannot update the screen.
- `token`: prepared preview or activation operation accepted by the shell.

Operations: get snapshot, preview a scene, update preview fields with
throttling, cancel preview, commit with base revision, and report failure
with a code and details. Keep the existing preview behavior usable when a
scene message is absent.

Rules:

- Prepare required palette and image data before animating. Old visuals
  remain until ready. Check `Image.Ready` and remembered image loading
  limitations; verify first-frame GPU upload separately.
- For A → B → C, ignore late B results and leave only a valid C target.
  If B is already visible, continue movement from current visual bounds and
  use the documented interruption policy rather than nesting animations.
- Closing the editor or losing its connection cancels preview. Committing
  deliberately keeps changes. An activation failure does not discard the
  user's draft; a write failure leaves the previous saved state valid.
- External edits conflict with the baseline as today. Do not rewrite files
  from a watched snapshot. Persist resources first, then settings last.
- The editor can run without a shell; it previews locally and can save.

## Initial compositions

### Classic

Classic is the current Lunar behavior packaged as the baseline composition:
existing panel and popups, no desktop widgets, existing wallpaper flow.
Upgrading users stay on Classic until they explicitly switch. It remains an
always-available fallback with minimal resource use.

### Penumbra

Penumbra is the first new composition. It keeps the existing top panel
layout for the first slice, and adds a restrained desktop layer:

- one primary clock and date group;
- one optional compact media group when an MPRIS source exists;
- no always-visible converter, weather, world clock or metrics card in MVP;
- one protected area that the user can choose to keep clear.

This validates shared services, per-output geometry, safe areas and switching
between a composition with no desktop widgets and one with live widgets
without coupling scene switching to palette or wallpaper changes.

### Later compositions

- **Observatory**: side cluster with clock, calendar, agenda, media and
  available metrics; opposite side free. Adds no fake values for absent
  battery/GPU or an unbuilt weather service.
- **Orbit**: signature clock/contour composition. Prototype and contrast
  testing precede implementation; do not animate continuously at idle.

## Compatibility, testing and delivery

Preserve `appearanceProfiles` format and existing settings keys. New scene
keys are optional; missing values mean Classic. Do not change existing
profiles on upgrade. Keep existing panel order validation untouched until
a migration is implemented.

Automated checks should cover:

- semantic token contrast, including accent text and intermediate states;
- two-font rendering with long Russian strings and 150% scale;
- static composition geometry at 1366×768, 1920×1080, 2560×1440 at 125%,
  4K at 150%, ultrawide and portrait;
- state continuity across Classic ↔ Penumbra: playing media, timer state,
  notification behavior and focus;
- A → B → C with delayed preparation, cancel, disconnect and restart;
- broken image, missing backend, failed partial wallpaper activation and
  retry reconciliation;
- hotplug during a transition, fractional scaling and unknown output keys;
- keyboard path, reduced motion and screen reader labels for new controls;
- idle resource baseline and memory stabilization after repeated switches.

Delivery order:

1. Document and approve tokens and contracts (this document).
2. Introduce semantic tokens, fix contrast, and migrate one vertical chain
   from panel to Control Center to Settings.
3. Extract shared media and clock models; add widget registry and tests.
4. Add the optional desktop surface for Classic and Penumbra without shader
   wallpaper transitions or an editor.
5. Extend preview IPC, persistence and activation reporting for safe scene
   switching, cancellation and rollback.
6. Add dynamic palette candidates, wallpaper backend refinements and motion.
7. Add the visual composition editor, Observatory, Orbit and optional
   larger features such as a dock or custom notification server.

Not in the first MVP: custom wallpaper renderer, animated wallpaper masks,
freeform drag editor, vertical panel, dock, own notification server, new
weather or world-clock services.
