export interface Role {
  id: string;
  title: string;
  company: string;
  location_raw: string;
  apply_url: string;
  normalized_locations: string | string[];
  description_text?: string;
  two_sentence_summary?: string | null;
  key_requirements?: string[] | string | null;
  match_score?: number | null;
  user_decision?: string | null;
}
