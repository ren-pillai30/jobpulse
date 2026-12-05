export interface Role {
  id: string;
  title: string;
  company: string;
  location_raw: string;
  apply_url: string;
  normalized_locations: string;
  description_text?: string;
}
