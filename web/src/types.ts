export interface Role {
  id: string;
  title: string;
  company: string;
  location_raw?: string | null;
  apply_url?: string | null;
  normalized_locations: string | string[];
  description_text?: string | null;
  two_sentence_summary?: string | null;
  key_requirements?: string[] | string | null;
  match_score?: number | null;
  user_decision?: string | null;
  detected_track?: string | null;
  detected_level?: string | null;
  stipend_ctc_info?: string | null;
  posted_at?: string | null;
  first_seen_at?: string | null;
  display_timestamp?: string | null;
  last_seen_at?: string | null;
  is_baseline?: boolean;
}

export type FeedbackAction = "relevant" | "not_relevant" | "applied";

export interface UserProfile {
  id: string;
  email?: string | null;
  discord_webhook_url?: string | null;
  email_notifications_enabled?: boolean;
  discord_notifications_enabled?: boolean;
  track_preferences: string[];
  level_preferences: string[];
  target_locations: string[];
  graduation_year?: number | null;
  max_experience_years: number;
  excluded_keywords: string[];
  custom_career_urls: string[];
  quiet_hours_start?: number | null;
  quiet_hours_end?: number | null;
  daily_alert_cap: number;
}
