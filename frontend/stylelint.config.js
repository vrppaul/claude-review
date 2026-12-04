// The stylesheet names the review's tokens and writes none of its own: a
// colour, a layer or a shadow is written down once, in tokens.css, for both
// themes, and named everywhere else — a token on its own, nothing added to
// it. Formatting is Prettier's.

import { readFileSync } from 'node:fs';
const A_LAYER = ['/^var\\(--cr-layer-[a-z-]+\\)$/'];
const A_SHADOW = ['/^var\\(--cr-shadow-[a-z-]+\\)$/', 'none'];
// The tints a notice's tones stand on, the warning's and the reader's, are laid by the library alone (lib/ui
// NoticeBar, Callout's warning, a washed Card in the warning's tone): a rule of another stylesheet naming one draws a
// notice its own way, as the page's own .cr-warning-bar drew the bar saying the review cannot be reached beside the
// library's
const A_NOTICE_TINT = ['/var\\(--cr-(warning|mark)-tint\\)/'];
// The colour of what fails is the library's alone (lib/ui Failure, and a Button and an Icon of tone danger), as
// eslint holds the markup to: a rule of another stylesheet painting with it says what failed its own way
const THE_COLOUR_OF_FAILING = ['/var\\(--color-error/'];
// A part of the library keeps its own room, named after it in tokens.css — a band's reach, a card's, a notice's and
// a track's room, a pane's widths and its gap, a button's and a field's heights, a turn's avatar and rows, a card of
// lists' gap and the reach of an item's light on it, the height of a head on the row under the header — and lays
// out what stands round it itself, so no rule outside the library names such a token: page rules hung threads past
// a band's reach, stacked blocks as far apart as a button is tall, and a thread's spine ended half as far down as
// the field to reply in stood tall. A pane's edge is a colour, not a room. Refused in every stylesheet but the
// library's, and the tokens' own
const A_LIBRARY_ROOM = [
	'/var\\(--cr-((band|card|notice|track|button|field|turn|lists-card|listed|head)-|pane-(gap|medium|wide|code))/'
];
// The functions that write a colour, and the curve a motion eases along: each written once, in tokens.css
const WRITTEN_IN_THE_TOKENS = [
	'rgb',
	'rgba',
	'hsl',
	'hsla',
	'hwb',
	'lab',
	'lch',
	'oklab',
	'oklch',
	'color-mix',
	'cubic-bezier'
];
// Every hue that says whose a thing is or what it means — the reader's, under every name it goes by (its mark, what
// they marked, a control, the keyboard's ring), the agent's, under its name as what is unread, done's, a warning's,
// an error's, what the diff added and removed — is drawn at a step of tokens.css's one ladder of strengths, named as
// that step, as the reader's mark was drawn at five strengths and the agent's at four. A mix naming one with a
// strength written anywhere in it, in any order and any space, is a step of its own; so is a colour made from one
// by the relative syntax. A colour written as numbers holds no alpha but a shadow's and the shade's, so no hue is
// written at a strength of its own that way either
const A_HUE = 'var\\(\\s*--(cr-(mark|agent|done|control|focus|unread|add|del)|color-(warning|error))[a-z-]*\\s*[,)]';
const A_HUE_AT_A_WRITTEN_STRENGTH = [`/color-mix\\((?=.*${A_HUE})(?=.*[\\d.]+%)/`, `/[a-z]+\\(from ${A_HUE}/`];
const AN_ALPHA_WRITTEN = ['/(rgb|hsl|hwb|lab|lch|oklab|oklch)a?\\([^)]*\\//'];
// Every property but those that may hold an alpha of their own: a shadow, and the shade laid behind a modal
const HOLDS_NO_ALPHA = '/^(?!--cr-(shadow-[a-z-]+|shade)$)/';
// The rules that move something, each by its whole selector, and no other: a button's or a segment's state
// easing in, a box filling as it is ticked and its check drawn in, a chevron turning, a side column the reader put
// away narrowing to its rail and back (held still while its edge is dragged, which it would trail), the column and
// its rail's marks coming in once the reader moved it, the chosen segment's ink sliding, a pane coming from its
// control, what the reader unfolded opening (a folder, a thread, a list), a field the reader opened coming in, a
// setting hanging on another opening (its padlock fading as its branch grows on into its words and they and its
// note come on), a note fading, work breathing, what arrived lit, the tour's light gliding. Whatever else is selected holds none, a
// row and a band the keys move above all, however a stylesheet selects them: the keys outrun it, and two rows
// would stand lit at once. Where a reader asked for less motion it
// all stops, in a stylesheet of its own that may say `none` and nothing else of motion; and eslint refuses motion
// written in the markup (MOTION_UTILITY, eslint.config.js)
const WHAT_MOVES = [
	'\\.cr-ui-button,\\s*\\.cr-ui-segment',
	'\\.cr-ui-checkbox-box',
	'\\.cr-ui-checkbox-check',
	'\\.cr-ui-icon',
	'\\.cr-ui-side-column-moving(:has\\(\\.cr-ui-grip:is\\(:active, :focus-visible\\)\\))?',
	'\\.cr-ui-column-coming',
	'\\.cr-ui-column-rail-marks-coming',
	'\\.cr-ui-segmented::before',
	'\\.cr-ui-pane-coming',
	'\\.cr-ui-unfolding',
	'\\.cr-ui-unfolding-fading',
	'\\.cr-ui-setting-hanging(::before)?',
	'\\.cr-ui-setting-lock',
	'\\.cr-ui-setting-note',
	'\\.cr-ui-pane-fading',
	'\\.cr-ui-note-time-left',
	'\\.cr-ui-dot-breathing(:nth-of-type\\(\\d\\))?',
	'\\.cr-ui-turn-landing::after',
	'\\.cr-sketch-writing',
	'\\.cr-marked',
	'\\.cr-guide-spot-gliding'
];
const MOTION_ELSEWHERE = { [`/^(?!(${WHAT_MOVES.join('|')})$)/`]: ['/^transition/', '/^animation/'] };
// Every size is taken off one scale, which tokens.css sets out: a number with a unit, either way up and in any
// case, is named there once and named everywhere else — every unit but those of a turn and of a grid's share,
// which are no size. Nothing is no size in any unit
const A_WRITTEN_SIZE = ['/(?<![\\w.-])-?(?!0[a-z]+\\b)\\d*\\.?\\d+(?!(deg|grad|rad|turn|fr)\\b)[a-z]+\\b/i'];
// And a line of a drawing, which takes its length as a bare number
const A_DRAWN_LINE = ['/^var\\(--cr-[a-z-]+\\)$/'];
// What stands apart, stands in or is set in stands one of the scale's steps of Tailwind's spacing, written as the
// step, never as the step's length multiplied out
const OFF_THE_SCALE = ['/--spacing\\((?!(0|0\\.5|1|1\\.5|2|3|4|6|8)\\))/'];
const THE_STEP_MULTIPLIED = ['/var\\(--spacing\\)/'];
// Words at one of the scale's sizes, at that size's leading, in one of its three weights or the weight of the words
// round them, never all three at once in a shorthand; and a thing seen whole, gone, or at a strength tokens.css
// names as one
const THE_SCALES_WORDS = {
	'font-size': ['/^var\\(--(text-(2xs|xs|sm|lg|xl)|cr-(code|comment)-size)\\)$/'],
	'line-height': ['/^var\\(--(text-(2xs|xs|sm|lg|xl)--line-height|cr-(code|comment)-leading)\\)$/'],
	'font-weight': ['/^var\\(--font-weight-(normal|medium|semibold)\\)$/', 'inherit'],
	font: ['inherit'],
	opacity: ['0', '1', '/^var\\(--cr-[a-z-]+-(faint|strength)\\)$/'],
	'stroke-width': A_DRAWN_LINE,
	'stroke-dasharray': A_DRAWN_LINE
};
// What a property may hold, in every stylesheet: a layer and a shadow by their tokens; words, a strength and a
// drawn line as the scale names them
const WHAT_A_PROPERTY_MAY_HOLD = { 'z-index': A_LAYER, 'box-shadow': A_SHADOW, ...THE_SCALES_WORDS };
// What scrolls down the page is a cr-scroller, as eslint holds the markup to: the box its contents are placed in, so
// words kept for a screen reader scroll with them and never stretch the page. Its rule, and the reading area's own,
// say so where they turn this off
const SCROLLS_DOWN = { '/^overflow(-y)?$/': ['/\\b(auto|scroll)\\b/'] };
// A class of the library's stylesheet is the library's to draw: its parts' own, and the three the page's drawings
// and words take from it, the states of what can be pressed, a comment's reading face and what is kept in sight. A
// rule of another stylesheet selecting one would lay a look over a part from outside, so none may
const SELECTORS_OF_THE_LIBRARY = [
	'/\\.cr-(ui-|(pressable|comment-body)(?![\\w-]))/',
	'/\\[data-role=[\'"]?kept-in-sight/'
];
// A comment's reading face is written once, in the library's rule of it (cr-comment-body): another stylesheet naming
// its size or leading writes it again, as a story's prose and its waiting room did
const THE_COMMENT_FACE = ['/var\\(--cr-comment-(size|leading)\\)/'];
// A token is declared once, in tokens.css: declared again under a rule of another stylesheet, it changes for all
// that rule holds, as a pane's edge once did for every button and box inside the pane. A part's own value takes a
// name of its own, set from the token (--cr-this-pane-edge)
const TOKENS_STYLESHEET = readFileSync(new URL('./src/styles/tokens.css', import.meta.url), 'utf8');
const TOKEN_NAMES = new Set(TOKENS_STYLESHEET.match(/(?<=^\s*--)[a-z][a-z0-9-]*(?=\s*:)/gm));
const A_TOKEN = `/^--(${[...TOKEN_NAMES].join('|')})$/`;
const A_TOKEN_REFUSED = {
	message: (name) => `${name} is a token, declared in tokens.css: give a part's own value a name of its own.`
};

export default {
	rules: {
		'property-disallowed-list': [[A_TOKEN], A_TOKEN_REFUSED],
		'color-no-hex': true,
		'color-named': 'never',
		'function-disallowed-list': WRITTEN_IN_THE_TOKENS,
		'declaration-property-value-allowed-list': WHAT_A_PROPERTY_MAY_HOLD,
		'declaration-property-value-disallowed-list': {
			'/.*/': [
				...A_WRITTEN_SIZE,
				...OFF_THE_SCALE,
				...THE_STEP_MULTIPLIED,
				...A_NOTICE_TINT,
				...THE_COLOUR_OF_FAILING,
				...THE_COMMENT_FACE,
				...A_LIBRARY_ROOM
			],
			...SCROLLS_DOWN
		},
		'no-duplicate-selectors': true,
		'declaration-no-important': true,
		'selector-disallowed-list': SELECTORS_OF_THE_LIBRARY,
		'rule-selector-property-disallowed-list': MOTION_ELSEWHERE
	},
	overrides: [
		{
			// The palette: where the colours, the sizes and the curves are written down, the library's rooms some in
			// terms of others, its spacing on the scale's steps, every hue on the ladder's
			files: ['src/styles/tokens.css'],
			rules: {
				'property-disallowed-list': null,
				'color-no-hex': null,
				'function-disallowed-list': null,
				'declaration-property-value-disallowed-list': {
					'/.*/': [...OFF_THE_SCALE, ...A_HUE_AT_A_WRITTEN_STRENGTH],
					[HOLDS_NO_ALPHA]: AN_ALPHA_WRITTEN
				}
			}
		},
		{
			// The library's stylesheets, which lay a notice's washes and its parts' rooms, and select its own classes
			files: ['src/styles/ui/*.css'],
			rules: {
				'declaration-property-value-disallowed-list': {
					'/.*/': [...A_WRITTEN_SIZE, ...OFF_THE_SCALE, ...THE_STEP_MULTIPLIED],
					...SCROLLS_DOWN
				},
				'selector-disallowed-list': null
			}
		},
		{
			// Where a reader asked for less motion: every element selected, and of motion only `none` said
			files: ['src/styles/less-motion.css'],
			rules: {
				'rule-selector-property-disallowed-list': null,
				// An override takes the rule's place, so the tokens' names are refused here as everywhere
				'property-disallowed-list': [A_TOKEN, '/^(transition|animation)-/'],
				'declaration-property-value-allowed-list': {
					...WHAT_A_PROPERTY_MAY_HOLD,
					'/^(transition|animation)$/': ['none']
				}
			}
		}
	]
};
