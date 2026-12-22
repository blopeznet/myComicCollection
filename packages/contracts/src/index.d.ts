export type Sha256 = string;

export interface Item {
  uid: string;
  number: string | null;
  title: string | null;
  cover: Sha256 | null;
  owned: boolean;
}

/** collections/<slug>.json: ítems en orden. Vacío en un tomo único. */
export interface CollectionFile {
  uid: string;
  items: Item[];
}

export interface CollectionSummary {
  uid: string;
  slug: string;
  title: string;
  publisher: string | null;
  format: string | null;
  format_detail: string | null;
  edition_status: string | null;
  is_single_volume: boolean;
  owned_count: number | null;
  total_issues: number | null;
  synopsis: string | null;
  authors: string[];
  tags: string[];
  covers: { thumb: Sha256 | null; medium: Sha256 | null; large: Sha256 | null };
  /** sha256 de collections/<slug>.json */
  sha256: Sha256;
}

export interface Asset {
  path: string;
  mime: "image/jpeg" | "image/png" | "image/webp";
  bytes: number;
}

export interface BundleIndex {
  schema_version: 1;
  generated_at: string;
  collections: CollectionSummary[];
  assets: Record<Sha256, Asset>;
}

/** vault.json: único fichero en claro del sitio publicado. */
export interface Vault {
  version: 1;
  kdf: { name: "PBKDF2"; hash: "SHA-256"; iterations: number; salt: string };
  /** DEK cifrada para cada usuario (base64). */
  users: string[];
}
