/**
 * StoryTangl shared type definitions.
 *
 * These interfaces mirror the payloads returned by the StoryTangl API.  They are heavily
 * referenced throughout the UI, so keeping them explicit and well documented makes
 * composables and stores significantly easier to work with.
 */

/**
 * Media roles supported by the API.
 */
export type MediaRole =
  | 'none'
  | 'image'
  | 'narrative_im'
  | 'info_im'
  | 'logo_im'
  | 'portrait_im'
  | 'avatar_im'
  | 'dialog_im'
  | 'cover_im'
  | 'audio'
  | 'voice_over'
  | 'dialog_vo'
  | 'music'
  | 'sfx'
  | 'video'
  | 'animation'

/**
 * Metadata describing a single media item.
 */
export interface JournalMediaItem {
  media_role: MediaRole
  url?: string
  data?: unknown
  orientation?: 'portrait' | 'landscape' | 'square' | string
}

export type JournalMediaItems = JournalMediaItem[]

/**
 * Helper dictionary keyed by media role for quick lookup in components.
 */
export type JournalMediaDict = Partial<Record<MediaRole, JournalMediaItem>>

/**
 * Runtime acknowledgment and story-session summary payloads returned by the API.
 */
export interface RuntimeInfo {
  status: string
  code?: string | null
  message?: string | null
  cursor_id?: string | null
  step?: number | null
  details?: Record<string, unknown> | null
  [key: string]: unknown
}

/**
 * Basic details about a story node, primarily used for debugging displays.
 */
export interface StoryNodeInfo {
  uid: string
  [key: string]: unknown
}

/**
 * High-level status information for the running engine instance.
 */
export interface SystemStatus {
  engine: string
  version: string
  uptime: string
  worlds: number
  users: number
  media?: JournalMediaItems
  media_dict?: JournalMediaDict
  app_url?: string
  api_url?: string
  guide_url?: string
  homepage_url?: string
}

/**
 * Authenticated user metadata.
 */
export interface UserInfo {
  user_id: string
  current_ledger_id: string | null
  user_secret: string
  created_dt: string
  last_played_dt?: string | null
  worlds_played: string[]
  stories_finished: number
  turns_played: number
  achievements?: string[]
}

export interface UserSecretResponse {
  api_key: string
  user_secret: string
  user_id?: string
}

/**
 * Optional configuration that allows worlds to adjust UI appearance.
 */
export interface UIConfig {
  brand_color: string
  brand_font?: string
}

/**
 * Detailed information about a world, including media and UI hints.
 */
export interface WorldInfo {
  label: string
  version?: string
  title?: string | null
  author: string | string[] | null
  date?: string
  comments?: string
  summary?: string
  ui_config?: UIConfig
  media?: JournalMediaItems
  media_dict?: JournalMediaDict
  guide_url?: string
  homepage_url?: string
  [key: string]: unknown
}

export type StyleHints = Record<string, unknown>

/**
 * Shared fields for styled journal payloads.
 */
export interface StyledJournalItem {
  uid: string
  text?: string
  label?: string
  icon?: string
  key?: string
  media?: JournalMediaItems
  media_dict?: JournalMediaDict
  style_id?: string
  style_cls?: string
  style_dict?: StyleHints
  style?: StyleHints
  [key: string]: unknown
}

/**
 * Individual dialog line rendered within a story block.
 */
export interface DialogBlock extends StyledJournalItem {
  label?: string
}

/**
 * Generic key/value item displayed in status panels.
 */
export interface JournalKVItem {
  key: string
  value?: number | string | unknown[]
  icon?: string
  style_id?: string
  style_cls?: string
  style_dict?: StyleHints
  style?: StyleHints
}

export type PrimitiveValue = string | number | boolean

export interface KvRow {
  key: string
  value: PrimitiveValue
  max?: PrimitiveValue | null
  delta?: number | null
  unit?: string | null
  hint?: 'bar' | 'fraction' | 'delta' | 'tag' | string | null
  emphasis?: 'ok' | 'warn' | 'danger' | 'subtle' | string | null
  hints?: PresentationHints | null
}

export interface ScalarValue {
  value_type: 'scalar'
  value: PrimitiveValue
}

export interface KvListValue {
  value_type: 'kv_list'
  items: KvRow[]
}

export interface ProjectedItem {
  label: string
  detail?: string | null
  tags?: string[]
}

export interface ItemListValue {
  value_type: 'item_list'
  items: ProjectedItem[]
}

export interface TableValue {
  value_type: 'table'
  columns: string[]
  rows: PrimitiveValue[][]
}

export interface BadgeListValue {
  value_type: 'badges'
  items: string[]
}

export interface ThemeTokens {
  primary: string
  accent?: string | null
  background?: string | null
}

export interface BrandingValue {
  value_type: 'branding'
  name: string
  logo_media?: string | null
  banner_media?: string | null
  light?: ThemeTokens | null
  dark?: ThemeTokens | null
}

/** A viewer preference value: never story state, never sent to the service. */
export type PreferenceValue = boolean | string

interface PreferenceBase {
  id: string
  label: string
  help?: string | null
  shortcut?: string | null
}

export interface BooleanPreference extends PreferenceBase {
  kind: 'boolean'
  default: boolean
}

export interface EnumPreference extends PreferenceBase {
  kind: 'enum'
  values: string[]
  default: string
}

export type PreferenceDeclaration = BooleanPreference | EnumPreference

/** The world-static `ui-preferences` channel: what a viewer may choose locally. */
export interface UiPreferencesValue {
  value_type: 'ui_preferences'
  preferences: PreferenceDeclaration[]
}

/** The world's declared logical stage (`ui-stage`), in pixels. */
export interface StageExtentValue {
  value_type: 'stage_extent'
  width: number
  height: number
}

export type SectionValue =
  | ScalarValue
  | KvListValue
  | ItemListValue
  | TableValue
  | BadgeListValue
  | BrandingValue
  | StageExtentValue
  | UiPreferencesValue

export interface ProjectedSection {
  section_id: string
  title: string
  kind?: string | null
  value: SectionValue
  hints?: StyleHints | null
}

export interface ProjectedState {
  channels: InfoAffordance[]
  sections: ProjectedSection[]
}

export interface InfoAffordance {
  channel_id: string
  label?: string | null
  shortcuts: string[]
}

export interface InfoState {
  version?: number | null
  dirty_channels?: string[]
  available_channels?: string[]
}

export type StoryStatus = ProjectedState
export type WorldSceneList = JournalKVItem[]
export type WorldList = WorldInfo[]

export type FragmentId = string

export interface PresentationHints {
  style_name?: string | null
  style_tags?: string[]
  style_dict?: StyleHints
  icon?: string | null
  [key: string]: unknown
}

export interface BaseStoryFragment {
  uid: FragmentId
  fragment_type: string
  content?: unknown
  label?: string | null
  origin_id?: string | null
  step?: number | null
  tags?: string[]
  [key: string]: unknown
}

export interface ContentStoryFragment extends BaseStoryFragment {
  fragment_type: 'content'
  content?: unknown
  source_id?: string | null
  content_format?: string | null
  format?: string | null
  hints?: PresentationHints | null
  presentation_hints?: PresentationHints | null
}

export interface AttributedStoryFragment extends BaseStoryFragment {
  fragment_type: 'attributed'
  who: string
  how: string
  media: string
  content?: unknown
  hints?: PresentationHints | null
}

/** Show bound media only while the viewer's preference holds one of `values`. */
export interface VisibilityBinding {
  preference_id: string
  values: PreferenceValue[]
}

/** Pick a clip by the viewer's values on `axes`: the first row matching all of them. */
export interface ClipBinding {
  axes: string[]
  rows: Array<{ values: PreferenceValue[]; clip: string }>
}

/**
 * Per-use staging advice, mirroring `tangl.presentation.hints.StagingHints`.
 * A numeric `media_x` is the image's horizontal centre and a numeric `media_y`
 * its bottom edge, each as a fraction of the stage; a name is a station.
 */
export interface StagingHints {
  media_shape?: string | number | null
  media_x?: 'left' | 'mid' | 'right' | number | null
  media_y?: 'top' | 'mid' | 'bottom' | number | null
  media_flip_h?: boolean | null
  media_timing?: string | null
  media_clip?: string | null
  media_visibility?: VisibilityBinding | null
  media_clip_binding?: ClipBinding | null
  [key: string]: unknown
}

export interface MediaStoryFragment extends BaseStoryFragment {
  fragment_type: 'media'
  content?: unknown
  /**
   * What this payload carries -- not what the fragment was authored as. The
   * service dereferences a RIT before sending, so a generated image arrives as
   * `url`, `data` or `xml` like any other.
   */
  content_format?: 'url' | 'data' | 'xml' | 'json' | 'path' | string
  media_type?: string | null
  /** Declared file format/container and MIME, not codec detection. */
  media_format?: string | null
  mime_type?: string | null
  media_role?: MediaRole | string | null
  presentation_handle?: string | null
  scope?: string | null
  staging_hints?: StagingHints | null
  /**
   * Present when the payload came from a resource in the inventory. The stage
   * keys figures on it, so a resource restated in a later step stays one
   * element; a client asking for another representation would key on it too.
   */
  rit_id?: string | null
  url?: string
  src?: string
  data?: unknown
  text?: string | null
}

export interface GroupStoryFragment extends BaseStoryFragment {
  fragment_type: 'group' | 'dialog'
  group_type?: string | null
  member_ids: FragmentId[]
  hints?: PresentationHints | null
  presentation_hints?: PresentationHints | null
  zone_role?: string | null
  constraints?: Record<string, unknown> | null
  layout_hints?: Record<string, unknown> | null
}

export interface PieceStoryFragment extends BaseStoryFragment {
  fragment_type: 'piece'
  piece_id?: FragmentId | null
  kind?: string | null
  realized?: boolean | null
  available?: boolean | null
  unavailable_reason?: string | null
  display_state?: string | null
  zone_ref?: FragmentId | null
  properties?: Record<string, unknown> | null
  cost?: Array<Record<string, unknown>> | null
  hints?: PresentationHints | null
  presentation_hints?: PresentationHints | null
}

export interface KvStoryFragment extends BaseStoryFragment {
  fragment_type: 'kv'
  content: KvRow[]
  hints?: PresentationHints | null
}

export interface CostPreview {
  ledger_key: string
  delta: number
  unit?: string | null
}

export interface Blocker {
  code: string
  message: string
  refs?: FragmentId[]
  /**
   * Whether `message` stands in for the choice text rather than annotating it.
   *
   * Most refusals are clauses about a choice the reader can already read.
   * When a world writes a whole sentence instead, repeating the offer beside
   * it says the same thing twice, and this says so. Safe to ignore: a client
   * that does renders both and is merely wordier.
   */
  replaces_text?: boolean
  [key: string]: unknown
}

export interface PieceConstraints {
  same_property?: string[] | null
  different_property?: string[] | null
  target_zone_ref?: FragmentId | null
  source_zone_ref?: FragmentId | null
  target_kind?: string[] | null
  predicate_ref?: string | null
}

export interface LengthValidator {
  kind: 'length'
  min?: number | null
  max?: number | null
}

export interface RegexValidator {
  kind: 'regex'
  pattern: string
  flags?: string | null
  message?: string | null
}

export interface EnumValidator {
  kind: 'enum'
  values: string[]
  case_sensitive?: boolean
}

export interface BackendValidator {
  kind: 'backend'
}

export type AcceptsValidator = LengthValidator | RegexValidator | EnumValidator | BackendValidator

export interface PickAccepts {
  kind: 'pick'
  cost_previews?: CostPreview[]
}

export interface TextAccepts {
  kind: 'text'
  required?: boolean
  placeholder?: string | null
  validators?: AcceptsValidator[]
}

export interface QuantityAccepts {
  kind: 'quantity'
  required?: boolean
  min?: number | null
  max?: number | null
  step?: number
  unit?: string | null
  ledger_ref?: string | null
  cost_previews?: CostPreview[]
}

export interface PiecesAccepts {
  kind: 'pieces'
  min?: number
  max?: number
  constraints?: PieceConstraints | null
}

export interface PlaceAccepts {
  kind: 'place'
  source_zone_ref?: FragmentId | null
  target_zone_ref?: FragmentId | null
  edge_ref?: FragmentId | null
  predicate_ref?: string | null
  source_constraints?: PieceConstraints | null
  required?: boolean
}

export interface LegacyPayloadAccepts {
  input: string
  payload_type?: string | null
  min?: number | null
  max?: number | null
  step?: number | null
  unit?: string | null
  placeholder?: string | null
  required?: boolean
  validators?: AcceptsValidator[]
}

export interface ComposePart {
  role: string
  accepts: PickAccepts | TextAccepts | QuantityAccepts | PiecesAccepts | PlaceAccepts
}

export interface ComposeAccepts {
  kind: 'compose'
  parts: ComposePart[]
}

/** A control panel. This client can't draw one, so it only needs to recognize it. */
export interface SettingsAccepts {
  kind: 'settings'
}

export type ChoiceAccepts =
  | PickAccepts
  | TextAccepts
  | QuantityAccepts
  | PiecesAccepts
  | PlaceAccepts
  | ComposeAccepts
  | SettingsAccepts
  | LegacyPayloadAccepts

export interface ChoiceUIHints {
  hotkey?: string | null
  icon?: string | null
  emphasis?: 'primary' | 'subtle' | 'warning' | 'danger' | string | null
  widget?: string | null
  source_kind?: string | null
  contribution?: string | null
  direction?: string | null
  time_delta?: unknown
  cost_previews?: CostPreview[]
  [key: string]: unknown
}

export interface ChoiceStoryFragment extends BaseStoryFragment {
  fragment_type: 'choice'
  edge_id: FragmentId
  text: string
  available?: boolean
  unavailable_reason?: string | null
  blockers?: Blocker[] | null
  accepts?: ChoiceAccepts | null
  ui_hints?: ChoiceUIHints | null
  payload?: unknown
}

export type PresentationTarget =
  | { kind: 'fragment'; fragment_id: FragmentId }
  | { kind: 'rit'; rit_id: string }
  | { kind: 'role'; media_role: string }
  | { kind: 'handle'; handle: string }

export interface ControlStoryFragment extends BaseStoryFragment {
  fragment_type: 'update' | 'delete'
  target: PresentationTarget
  payload?: Record<string, unknown> | null
  patch_kind?: 'content' | 'presentation'
  media_action?: 'restart' | null
  media?: MediaStoryFragment | null
}

export interface RollStoryFragment extends BaseStoryFragment {
  fragment_type: 'roll'
  label?: string | null
  kind?: string | null
  inputs?: Record<string, unknown> | null
  outcome?: string | null
  narrative?: string | null
  against?: Record<string, unknown> | null
  ritual_hints?: Record<string, unknown> | null
}

export type StoryFragment =
  | ContentStoryFragment
  | AttributedStoryFragment
  | MediaStoryFragment
  | GroupStoryFragment
  | PieceStoryFragment
  | KvStoryFragment
  | ChoiceStoryFragment
  | ControlStoryFragment
  | RollStoryFragment
  | BaseStoryFragment

export interface UxEvent {
  event_id: string
  event_type: string
  message: string
  presentation: 'inline' | 'interrupt'
  replay: boolean
  severity: 'info' | 'success' | 'warning' | 'error'
  details?: Record<string, unknown>
}

export interface GrammarVerb {
  verb: string
  aliases?: string[]
  frames?: string[] | null
}

export interface GrammarNoun {
  noun: string
  aliases?: string[]
  piece_ids?: FragmentId[]
}

export interface GrammarHint {
  verbs?: GrammarVerb[]
  nouns?: GrammarNoun[]
  placeholder?: string | null
  examples?: string[]
}

export interface RuntimeMetadata {
  grammar?: GrammarHint
  [key: string]: unknown
}

export interface RuntimeEnvelope {
  cursor_id?: string | null
  step?: number | null
  fragments: StoryFragment[]
  ux_events?: UxEvent[]
  last_redirect?: Record<string, unknown> | null
  redirect_trace?: Array<Record<string, unknown>>
  metadata?: RuntimeMetadata
  /** Synchronization state, never a new audible event. Explicit null clears music. */
  presentation?: { music: StoryFragment | null }
}

export interface StorySceneModel {
  key: string
  uid: FragmentId
  memberIds: FragmentId[]
  metadata?: Record<string, unknown>
}
