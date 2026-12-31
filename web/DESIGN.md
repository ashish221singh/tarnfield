# Tarnfield · Workspace design guide

**Design decision** — Make it possible to scan a morning queue quickly and read one complicated file carefully. Use alignment, type weight and space to distinguish those tasks. Keep the underlying documents easy to reach.

[Open the running desk](http://127.0.0.1:8741/) · [Earlier study](study.html) · [Surface and spacing tokens](finish.css) · [Synthetic source packets](../samples-v4/)

The live desk starts empty. A top banner opens twelve sample stories with original broker mail and attachments. One explicit live run admits one case after validation. Show the next action for the signed-in reviewer, oldest case first. My work separates actionable files from waiting. Shared submissions includes completed files and pairs each operational task with its owner across profiles. The sidebar opens recent cases and collapses to an icon rail. The work area keeps recommendations beside the human action, with direct links to emails, pages and rows. On narrow screens the conversation stays primary and the evidence opens as a drawer. The test guide can open any supported walkthrough. A user can inspect evidence without leaving an open form.

Recent keeps the IDs of opened submissions for the current browser tab across refreshes and profile changes. A newly opened file enters at the top. Reopening a listed file only selects its row. A successful question or saved workflow action moves it to the top. Starting a fresh workspace clears this list. The sorted work queue remains independent.

The earlier study is preserved separately in study.html. It uses the original 12 sample broker emails and their initial attachments. The written prompts, task groups and deadline summaries are editorial examples. They cannot be used as model output or a decision engine. My work uses eight illustrative assignments for Sarah. All submissions and global search cover all twelve files. The queue filter offers Due today, Starred and individual brokerages. Recent shows up to four distinct files after opening them. Stars and history live only until refresh. No messages are sent. Regenerate the fixture with `python -m scripts.preview_data` from the project root.

## Opening a submission

Start with a short conversational reading of the broker’s goal. Put each finding next to its evidence. When a broker needs to clarify something, show the main reason and action in plain language. After a reply, explain what changed, cite the source and identify what needs verification. Keep detailed checks in Case details & history under Sources and File analysis. Live analysis labels checked agent output. Verified replay appears only in seeded regression tests. When no verified agent output is available, use local checks and the synthetic case templates.

The guide is a separate layer for simulation, role changes and resetting the demo. Keep real actions in the submission. A saved request must match its preview. The guide supports branch choices and never submits a decision. Keep the guide above the profile in the left rail. The conversation must keep its scroll position and width when the guide opens. Show the current suggestion as soon as there is a case in the queue. On compact screens or with a collapsed rail, show Guide and the next step below the workspace. Open details on request. Show me where highlights the next action or missing required field. The profile button changes reviewers on the same submission. Close or finish a task before switching roles. Use the logo gradient for primary actions and checked boxes. Use a darker fill when the operating system requests increased contrast.

## Agent findings in the conversation

Use the reviewer’s role and the current revision to select findings. Surface one recommendation, then the permitted next action and its evidence. Keep a recommendation separate from a human decision. Preserve the reviewer’s work when opening sources. Put the reason and additional findings under **Why this matters** and the full source observations in File analysis. Once a human acts, label the older suggestion separately. When a new revision arrives, show what changed and what still needs verification.

Use one Tarnfield Agent identity across the brief and all answers. Keep the simulation guide focused on the next task and reviewer. The server handles provider access and reassessment. The composer has no mode selector. On a live desk, route all sent messages to the same read-only agent. Keep calculations, draft controls and human approvals in the application. Show progress while waiting. Once complete, lead with the answer and its citations. A withheld answer offers a return to local evidence.

## Review and decision handoffs

Keep the next decision and its reason together. Show open checks before the contact or authority actions. A received document can still require human verification. Place notes, linked sources and additional fields in Review details. In the review form, group coverage, site values and claims, then describe what saving will leave open. The server controls eligibility for individual actions.

Use 24px between review sections, 20px between fields and 8px from labels to controls. At widths below 540px inside a form, stack the paired controls and building rows. Keep the native select and wrap long choices. A single available schedule or claims report displays as a read-only fact. Offer a picker for multiple revisions. Show each building’s address, amounts and use in one row. Group source links with their section and keep the panel title, first tab and content on one left edge. On phones the header button shortens to Case details.

Use one conversation layout for all profiles. Assistants see the result of sharing their evidence. Underwriters see authority checks, referral choices and broker obligations. A senior reviewer must accept the referral before acting. Chief review stops at acceptance in this exercise. Compliance starts with decision records, with the full history one step away.

## Evidence and interpretation

| Reference | What the public material shows | Our decision |
|---|---|---|
| [Legora design team](https://legora.com/blog/legora-design-studio) and [interview with Anton Reimertz](https://verifiedinsider.substack.com/p/inside-an-ai-native-design-team) | Restraint and a subtle treatment of glass in the product | Use depth in the shell. Keep figures and sources on opaque white. Avoid gradient text and blur over evidence. |
| [Legora Lists](https://legora.com/product/lists) · [queue image](https://framerusercontent.com/images/Sm9WM4am5oQuhsqw63FCzC6U.webp?height=1320&width=1320) · [file image](https://framerusercontent.com/images/gwaweqmSjG1XIzeAjrFyUX5HPLA.webp?height=1320&width=1320) | Restrained horizontal rules, stronger titles, small status marks and a selected record with navigation | Let a row open directly. Use a full file when a schedule needs more width. Restore the previous context on return. |
| [Tabular Review](https://legora.com/product/tabular-review) and [Fact Intelligence](https://legora.com/product/fact-intelligence) | Source-linked findings, review and comparison of conflicting accounts | Put the finding, broker request and source within one view. Give corrections a version history in the connected product. |

Legora’s published art supports judgments about proportions. No internal type scale, CSS measurements or authenticated scrolling behavior was verified. All measurements below belong to Tarnfield.

## 01 · Space

- Use a 4px base with 8px increments for most groups. Within a row allow 3–6px for title and secondary text, 8–12px between icon and label, 16px between columns and 24–32px between unrelated sections. Never reduce spacing to keep an entire company name on one line.
- Use a 220px translucent sidebar with a 10px inset and a 60px header inside submissions. The queue uses the remaining canvas with equal side margins of 3.1% bounded to 24–60px on wide screens. A 1440px display leaves about 38px per side. Keep the date on the title line where space permits.
- The sidebar toggle sits beside a compact 14px name and a 23px orange mark. Search is the raised surface. Primary navigation uses outlined icons and a pale orange selection. A hairline separates each group. Collapse to a 64px icon rail that keeps search, My work and Shared submissions. Show a back link only inside a submission. Up to 900px the rail becomes a dismissible drawer. Use 20px queue margins when the canvas is at most 760px wide and 16px at 500px and below. Move owners beneath tasks on narrow screens.
- Use a single dividing line between rows, with a 74px minimum and room for long names. One actionable submission gets a larger row with inline labels and a clear way to open the file. Empty states point to another relevant list.

## 02 · Typography

| Element | Face | Size and line height | Weight |
|---|---|---|---|
| Page title | Newsreader | 30–40px at 1.14 | 470 |
| File name | Newsreader | 26–40px at 1.14 | 470 |
| Review task | Newsreader | 25px at 1.3 | 500 |
| Broker email | DM Sans | 13.5px at 1.65 | 400 |
| Company | DM Sans | 14 / 20px | 550 |
| Navigation, tasks and evidence | DM Sans | 13 / 20px, 14.5px for conversation text | 400–550 |
| Broker, time and field value | DM Sans | 13 / 19–20px | 400 |
| Column and section labels | DM Sans | 12–13px at 1.5 | 480–520 |

Aim for 45–65 characters in longer paragraphs. Use tabular figures for times and values. Align financial amounts to the right on wide screens. Keep exact figures in the schedule and distinguish a subtotal in the summary. Use one clock format and indicate the time zone.

## 03 · Colour and icons

| Role | CSS value | Use |
|---|---|---|
| Primary | #222321 | Name, selected tab, heading |
| Body | #42433F | Tasks and correspondence |
| Secondary | #60625F | Broker, time, metadata |
| Cloud white and white | #F5F5F5, #FFFFFF | Uniform neutral canvas, smooth source documents and translucent white sidebar |
| Dividers | #E2E2E2, #DBDBDB | Decorative separation |
| Focus | #326CA4 | 2px outline with 2px offset |
| Warning | #794400 on #FFFBEF | Damaged or unreadable evidence |

Lucide outlines use a 1.65 stroke at a 24-unit viewBox, rendered at 16px for navigation, 16px for secondary actions and 14px for chevrons. Give icon buttons accessible names and 30–40px targets. Never make a user infer permission, missing evidence or readiness from a colour. Use small corner radii on grouped controls and reserve larger radii for the outer canvas. Use a shallow shadow on raised surfaces.

## 04 · Scrolling and focus

- Use one primary scroll area. Keep the workspace bar and sidebar stable. The sidebar scrolls only when it exceeds the viewport. Keep list headings pinned during long scans. Leave enough scroll padding for a focused row to clear the header.
- Align the assessment, suggested questions and composer in one column capped at 704px. Keep the file panel closed on first open. Keep sources, mail and history in a separately scrolling panel. At 1130px and below, that panel opens over the conversation. Closing it restores access to the draft.
- Give the composer a full-width writing area and a single Send control at the lower right. Shift+Enter adds a line. Enter sends. Grow the writing area to the smaller of 180px and 23% of the viewport height, then scroll.
- Queue entry and tab changes use the same upward reveal as the conversation, with a short capped stagger. Search, back navigation and reduced motion skip the reveal. Use native scroll.
- Cmd/Ctrl K opens search. Escape closes the navigation drawer or returns from a file. Restore the previous queue, scroll offset and row focus when the item remains visible. Make keyboard focus visible on every control.

## 05 · Conversation and identity

The orange T connects the workspace, its analysis and its answers. Identify recorded examples and keep detailed analysis provenance in the case panel. The T uses the primary gradient from the [Brave lion SVG](https://brave.com/static-assets/images/brave-logo-sans-text.svg), with #FF5500 through 41% and #FF2000 from 58.2%. The [shared palette](brand.css) uses #FF5500 for active indicators. Use white labels over the shared logo gradient on primary actions, a fine border on white secondary actions and quiet text for tertiary actions. Use a one-pixel shadow for controls and a second diffuse shadow for floating surfaces. The canvas stays neutral.

White text on the bright gradient falls below 4.5 to 1 for small labels. Increased contrast mode uses #BB3000. Forced colors retain native checkboxes.

- Follow the [Radix spacing scale](https://www.radix-ui.com/themes/docs/theme/spacing) with 4, 8, 12, 16, 20, 24 and 32px tokens. Use DM Sans for controls and body text. Reserve Newsreader for queue, case, form and guide titles. Both variable fonts are served locally with their SIL Open Font License files in assets/.
- Adapt the answer to its evidence, following the approach in [How We Designed Muse](https://muse.ai/blog/how-we-designed-muse). Show a proportional bar for a complete cost breakdown, date fields for loss history and a provisional tier for authority. Suppress a tier when the schedule is unresolved. The backend checks each decision.
- Keep a single composer and place suggested questions under the latest answer inside the scrolling conversation. Group incoming and outgoing mail as an expandable [conversation](https://support.google.com/mail/answer/5900?hl=en). Keep system timestamps in History.
- Adapt the [AI Elements shimmer](https://elements.ai-sdk.dev/components/shimmer) to the active status only. Show the five progress segments for Copilot stages reported by the backend. A full SuperFlow run uses an indeterminate wait. Offline lookup answers immediately. Use a 340ms phrase reveal, a 460ms panel entrance and a reduced-motion fallback. All effects use native CSS or browser animations.

### Evidence and controls

1. Keep the broker request, agent finding, current rule and human action distinguishable. Give each material finding its source and revision. Link directly to a page or cell where known. Preserve uncertainty if evidence is damaged.
2. Show how a replacement changes the previous figures and what remains open. Let the sender choose the approved questions and preview the resulting draft. Require a human to review outgoing correspondence.
3. Display the applicable authority, proposed recipient and named broker-response owner. Require a human rationale for every quote, decline and referral. Keep internal referrals and external replies separate.
4. Use the current server snapshot for every action. On a late correction, present the change and hold stale actions. Retain the earlier record.

### Review and handoff

- Organize the review into Coverage, Property, Claims and Note. Keep the current source beside the relevant heading. Put each confirmation after the facts it covers. If an edit affects a confirmation, clear that check.
- On wide forms align the policy term and limit with the two field columns. Right-align property amounts and show one subtotal. Under 590px of form width, group each building’s values and use under its address. Keep the claim number, coverage, status and incurred amount together.
- Keep notes and selected values in place while a source or conversation is open. Make the composer compact while a form is active. Move keyboard focus to the first missed requirement and describe what to fix there.
- Distinguish a partial handoff from a finished review. Name the recipient, identify open checks and show who owns the broker response. After saving, confirm the action and prioritize a single next step. A decision notice can still leave terms due in the policy system.
- Keep simulation guidance separate from the reviewer’s actions. Chief acceptance ends the in-app referral path. Compliance inspection is read-only.

## 06 · Review before release

- Inspect 320, 390, 768, 1024, 1280 and 1440px layouts, plus text zoom and keyboard-only use. Ensure a long company name wraps cleanly, deadlines stay legible and every attachment remains reachable.
- Check [contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html), [target size](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html) and [unobscured focus](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html). Aim for 4.5 to 1 for ordinary text. Automated checks cover only part of accessibility.
- Ask a reviewer to identify the oldest submission and the one due today. Ask a second reviewer to explain why five Elmstead spreadsheet rows represent four sites. Check that both can return to the same place in the queue. These are proposed user tests.
