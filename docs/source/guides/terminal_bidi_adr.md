# Terminal Bidirectional (BiDi) Rendering Strategy (ADR)

As `findfmt` prepares to ship Right-to-Left (RTL) localization catalogs starting with Urdu (`ur`,
[#219](https://github.com/bdperkin/findfmt/issues/219)) and Arabic (`ar`,
[#225](https://github.com/bdperkin/findfmt/issues/225)) and extending to Persian (`fa`), Hebrew (`he`),
Kurdish (`ku`), and N'Ko (`nqo`), this document compares terminal bidirectional rendering strategies,
evaluates behavior across major terminal emulators, and records our Architecture Decision Record (ADR) for
[#448](https://github.com/bdperkin/findfmt/issues/448) (Parent:
[#229](https://github.com/bdperkin/findfmt/issues/229), Epic:
[#276](https://github.com/bdperkin/findfmt/issues/276)).

______________________________________________________________________

## 1. Security Masking vs. RTL Layout Scope

`findfmt` already defends against Trojan Source filename spoofing
([#362](https://github.com/bdperkin/findfmt/issues/362) /
[#403](https://github.com/bdperkin/findfmt/pull/403)) in `mask_control_characters()`
(`src/findfmt/utils/strings.py`): in interactive TTY display modes, untrusted filesystem strings have all
Unicode Format (`Cf`) control characters—including `U+202E` Right-to-Left Override (`RLO`), `U+2066`–`U+2069`
BiDi isolates (`LRI`, `RLI`, `FSI`, `PDI`), and `U+200E`/`U+200F` directional marks—masked with `?`.

That control is strictly a **security boundary** on untrusted input paths and filenames:

- Legitimate non-`Cf` RTL script characters (Arabic, Urdu, Persian, Hebrew, N'Ko letters and combining marks)
  pass through intact.
- `#403` does **not** address visual RTL/BiDi layout, combining-mark cell width calculation, table border
  alignment, tree connector stability, or HTML document directionality (`dir="rtl"`).

Those presentation concerns are the scope of this ADR and its follow-up tasks
([#449](https://github.com/bdperkin/findfmt/issues/449) and
[#450](https://github.com/bdperkin/findfmt/issues/450)).

______________________________________________________________________

## 2. Terminal Compatibility Matrix

The table below summarizes how five widely deployed terminal emulators—plus non-TTY Unix pipelines, terminal
screen readers, and web browsers (`--format html`)—handle **Option 1 (Logical Order / Implicit Terminal
BiDi)** versus **Option 2 (Application-Side Visual Pre-Reordering via `python-bidi` + `arabic-reshaper`)**.
Reference specification: the freedesktop.org Terminal BiDi specification (`UAX #9` implicit vs. explicit
mode).

| Target Environment             | Implicit BiDi & Shaping Behavior                                                                                            | Option 1: Logical Order (Implicit BiDi)                                                                                | Option 2: `python-bidi` Pre-Reordering                                                                               |
| :----------------------------- | :-------------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------- |
| **GNOME Terminal / `VTE`**     | Full freedesktop.org BiDi spec (`VTE >= 0.58`); implicit `UAX #9` reordering + `HarfBuzz` Arabic shaping enabled by default | Native RTL order, Arabic shaping, intact copy/paste and buffer search                                                  | **Broken (double reversal)** unless app emits non-portable `CSI 8 l` explicit-mode escapes that risk stuck TTY state |
| **`Konsole` (KDE / Qt)**       | Built-in `UAX #9` BiDi reordering + `HarfBuzz` Arabic shaping enabled by default (`Konsole >= 21`)                          | Native RTL order, Arabic shaping, intact copy/paste and search                                                         | **Broken (double reversal)**; garbled backwards RTL strings                                                          |
| **`mlterm`**                   | Native `FriBidi` reordering + Arabic shaping enabled by default                                                             | Native RTL order, Arabic shaping, intact copy/paste and search                                                         | **Broken (double reversal)**; garbled backwards RTL strings                                                          |
| **Windows Terminal**           | `DirectWrite` / `AtlasEngine` Arabic glyph shaping; implicit line-level `UAX #9` BiDi reordering tracked upstream (`#538`)  | Connected Arabic glyphs, exact copy/paste and search; RTL word order improves automatically as upstream ships `UAX #9` | Temporary visual order on older builds, but breaks copy/paste, search, and **double-reverses** once upstream ships   |
| **`iTerm2` (macOS)**           | `CoreText` renders Arabic/Hebrew glyphs without implicit line-level `UAX #9` reordering by default (`#2058` / `#7254`)      | Exact copy/paste, search, and `VoiceOver` speech; RTL runs display visually LTR until terminal BiDi lands              | Visual-only workaround that breaks copy/paste, terminal search, `VoiceOver`, and future terminal BiDi updates        |
| **Pipes & Non-TTY Streams**    | No terminal renderer (`xargs -0`, `grep`, `jq`, `csvcut`, redirected files, `--output`)                                     | **Exact logical UTF-8** required by every downstream tool and script                                                   | **Corrupts data** unless strictly disabled on non-TTY streams                                                        |
| **Screen Readers (`WCAG AA`)** | `Orca`, `NVDA`, `JAWS`, `VoiceOver` read terminal text buffers in logical order (`ACCESSIBILITY.md`)                        | Correct natural pronunciation of Arabic, Urdu, Persian, and Hebrew text                                                | **Breaks accessibility**: screen readers pronounce visually reversed words backwards                                 |
| **HTML (`--format html`)**     | All browsers implement full `UAX #9` + shaping natively via `<html lang="..." dir="...">` and `<bdi>`                       | Full native RTL layout when paired with `dir="rtl"` and `<bdi>` path isolation (`#449`)                                | **Broken (double reversal)** in every browser                                                                        |

______________________________________________________________________

## 3. Options Evaluated

### 3.1. Option 1: Implicit Terminal BiDi (Logical Order + Targeted Formatter/HTML Hardening)

Emit all terminal output in **logical Unicode order** with zero visual pre-reordering, relying on BiDi-aware
terminals (`GNOME Terminal` / `VTE`, `Konsole`, `mlterm`) to apply `UAX #9` reordering and contextual shaping,
while hardening `findfmt`'s own formatters in `#449`:

- **Strengths:**
  - Zero risk of double reversal on BiDi-aware terminals (`VTE`, `Konsole`, `mlterm`) or future upgrades to
    `Windows Terminal` and `iTerm2`.
  - Preserves logical copy/paste fidelity, terminal search, Unix pipe compatibility, and `WCAG 2.1 AA` screen
    reader speech order (`ACCESSIBILITY.md`). Note that in interactive TTY display mode, `#403` deliberately
    masks all Unicode `Cf` characters as `?`—including legitimate join-control characters such as Persian
    `U+200C` (Zero-Width Non-Joiner)—so copying a masked TTY filename will not reproduce stripped `Cf` code
    points (use piped output, `-N` / `--literal`, or `-0` / `--print0` when exact byte reproduction is
    required).
  - Adds **zero new runtime dependencies** (no `python-bidi` or `arabic-reshaper`, keeping pure-Python and
    native `cp311-abi3` wheels lean with minimal dependencies).
  - Keeps `rich.cells.cell_len()` width math aligned with logical code points instead of diverging on
    `arabic-reshaper` presentation-form ligatures (such as `lam-alef`).
- **Trade-Offs:**
  - Legacy or non-BiDi terminals (`iTerm2`, older `Windows Terminal` builds, `xterm` without BiDi) display RTL
    runs visually left-to-right until those emulators enable implicit `UAX #9` support.
  - Mixed-direction table cells and tree labels still require careful combining-mark cell-width verification
    and safe boundary handling in `#449` so table borders (`│`) and tree connectors (`├──`, `└──`) stay
    aligned.

### 3.2. Option 2: Application-Side Visual Pre-Reordering (`python-bidi` + `arabic-reshaper`)

Run `bidi.algorithm.get_display()` (and `arabic_reshaper.reshape()` for Arabic/Urdu/Persian) inside visual
formatters before printing to a TTY.

- **Strengths:**
  - Forces right-to-left visual glyph ordering on non-BiDi terminals (`iTerm2`, legacy `xterm`).
- **Drawbacks (Disqualifying):**
  - **Double Reversal on Modern Terminals:** Produces unreadable backwards text on `GNOME Terminal` / `VTE`,
    `Konsole`, and `mlterm` because no portable `terminfo` capability or environment variable reliably reports
    whether an emulator (or remote `SSH` / `tmux` / `screen` session) has implicit BiDi active.
  - **Accessibility & Data Corruption:** Reversed visual text breaks screen readers (`Orca`, `NVDA`,
    `VoiceOver`), breaks copy/paste of filenames and messages, and breaks terminal buffer search.
  - **Terminal State Hazard:** Emitting ECMA-48 `CSI 8 l` (explicit BiDi mode) to suppress terminal BiDi is
    unsupported across most non-`VTE` terminals and leaves the user's shell permanently corrupted if `findfmt`
    terminates via `SIGKILL` or an abrupt pipe close.
  - **Dependency & Width Mismatch:** Introduces two runtime packages (`python-bidi` and `arabic-reshaper`) and
    converts Arabic code points into Presentation Forms-B (`U+FE70`–`U+FEFF`), breaking Unicode normalization
    and cell-width assumptions in `Rich`.

### 3.3. Option 3: No Reordering / No-Op

Emit logical order and make zero formatter, width, HTML, or test changes.

- **Drawbacks:**
  - Leaves real rendering defects unaddressed even on BiDi-aware terminals: zero-width combining marks (Arabic
    `harakat` `U+064B`–`U+065F`, Hebrew `niqqud` `U+0591`–`U+05C7`, Urdu diacritics) in `cell_width()` /
    `pad_to_cell_width()`, mixed RTL/LTR cell alignment and border bleed in `RichTableFormatter` /
    `RichTreeFormatter`, missing `dir="rtl"` and `<bdi>` path isolation in `HtmlFormatter`, and zero automated
    RTL CI regression tests.

______________________________________________________________________

## 4. Architecture Decision Record (ADR): Terminal BiDi Rendering

- **Status:** Accepted
- **Issue:** [#448](https://github.com/bdperkin/findfmt/issues/448) (Parent:
  [#229](https://github.com/bdperkin/findfmt/issues/229), Epic:
  [#276](https://github.com/bdperkin/findfmt/issues/276))

### 4.1. Decision

We adopt **Option 1: Implicit Terminal BiDi (Logical Unicode Order + Targeted Formatter and HTML Hardening)**
as `findfmt`'s terminal bidirectional rendering strategy.

Specifically:

1. **Logical Order Everywhere:** `findfmt` **must not** visually pre-reorder strings with `python-bidi` or
   reshape code points with `arabic-reshaper`, and **must not** emit ECMA-48 explicit-BiDi terminal mode
   escapes (`CSI 8 l`).
2. **Preserve `#403` Security Boundaries:** `mask_control_characters()` (`src/findfmt/utils/strings.py`)
   continues to mask all untrusted Unicode `Cf` format characters from filesystem paths and filenames in
   interactive TTY modes. Raw/piped and machine-readable outputs (`-0` / `--print0`, `-N` / `--literal`,
   `json`, `jsonl`, `yaml`, `csv`, `tsv`, `xml`) continue to emit unchanged logical strings with zero injected
   BiDi control characters.
3. **Targeted Layout Hardening (`#449`):** Instead of visual reordering, `#449` focuses strictly on
   logical-order layout correctness:
   - Verify and fix `cell_width()` / `pad_to_cell_width()` (`src/findfmt/utils/strings.py`) and
     `RichTableFormatter` / `RichTreeFormatter` (`visual.py`, `tree.py`, `_tree_helpers.py`) for RTL letters,
     zero-width combining marks (`harakat`, `niqqud`), and mixed RTL catalog text + LTR file paths/numbers so
     table borders and tree connectors stay aligned without ragged columns or directional bleed.
   - Add locale- and script-aware `dir="rtl"` on `<html>` alongside the existing `<html lang="{lang}">`
     attribute for RTL locales and scripts (`ar`, `ur`, `fa`, `he`, `nqo`, and Perso-Arabic Kurdish `ku_Arab`
     / `ckb`, while keeping Latin-script Kurdish `ku` / `ku_Latn` as `dir="ltr"`), and wrap file paths in
     `<bdi>` (using HTML's automatic first-strong directionality rather than forcing `dir="ltr"` on RTL
     filenames) inside `HtmlFormatter` (`src/findfmt/formatters/_html_template.py`, `html_formatter.py`).
4. **Cross-Platform RTL Verification (`#450`):** Lock in logical-order invariants, combining-mark cell widths,
   border alignment, HTML `dir="rtl"` / `<bdi>` output, and `#403` override masking across Linux, macOS, and
   Windows CI using deterministic Arabic (`ar`), Urdu (`ur`), Persian (`fa`), and Hebrew (`he`) fixtures.

### 4.2. Consequences & Follow-Up Issue Alignment

- **Dependencies:** Zero new runtime dependencies added to `pyproject.toml`.
- **Follow-Up Issues Updated to Match This ADR:**
  - **[#449](https://github.com/bdperkin/findfmt/issues/449) (`v1.6.1`):** Scoped to logical-order
    `RichTableFormatter` / `RichTreeFormatter` width, combining-mark, and mixed RTL/LTR cell alignment +
    `HtmlFormatter` script-aware `dir="rtl"` and `<bdi>` path isolation (explicitly excluding `python-bidi` /
    `arabic-reshaper`).
  - **[#450](https://github.com/bdperkin/findfmt/issues/450) (`v1.6.1`):** Scoped to cross-OS RTL fixtures and
    logical-order snapshot/width-invariant tests across `table`, `tree`, `text`, and `html` formatters
    covering `ar`, `ur`, `fa`, and `he` (plus combining diacritics and `#403` BiDi-override adversarial
    filenames).
  - **[#229](https://github.com/bdperkin/findfmt/issues/229) &
    [#276](https://github.com/bdperkin/findfmt/issues/276):** Parent tracking descriptions aligned with Option
    1 (implicit terminal BiDi + logical-order formatter hardening) so future `v1.6.1`+ RTL catalog
    contributions (`#219` `ur`, `#225` `ar`, `#263` `fa`, `#264` `ku`, `#259` `nqo`) follow one consistent
    contract.
