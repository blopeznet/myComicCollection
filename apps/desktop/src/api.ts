import { convertFileSrc, invoke } from "@tauri-apps/api/core";

export interface Summary {
  uid: string;
  title: string;
  publisher: string | null;
  format: string | null;
  owned_count: number | null;
  total_issues: number | null;
  cover_thumb: string | null;
  hidden: number;
  deleted: number;
  missing_since: string | null;
}
export interface Item {
  uid: string;
  number: string | null;
  title: string | null;
  cover: string | null;
  owned: number;
  notes: string | null;
  hidden: number;
  deleted: number;
  missing_since: string | null;
}
export interface Collection extends Summary {
  format_detail: string | null;
  edition_status: string | null;
  synopsis: string | null;
  authors: string[];
  tags: string[];
  cover_medium: string | null;
  notes: string | null;
  items: Item[];
  overridden: string[];
}
export interface Report {
  new_collections: number;
  collections: number;
  items: number;
  missing: number;
  conflicts: string[];
  warnings: string[];
}
export type Patch = Record<string, unknown>;

export const cover = (hash: string | null) => (hash ? convertFileSrc(hash, "cover") : "");

export const api = {
  list: () => invoke<Summary[]>("list_collections"),
  get: (uid: string) => invoke<Collection>("get_collection", { uid }),
  save: (uid: string, patch: Patch) => invoke<void>("save_entity", { uid, patch }),
  reset: (uid: string, fields: string[]) => invoke<void>("reset_fields", { uid, fields }),
  createCollection: (title: string) => invoke<string>("create_collection", { title }),
  createItem: (collectionUid: string, number: string, title: string) =>
    invoke<string>("create_item", { collectionUid, number, title }),
  setCover: async (uid: string, file: File) =>
    invoke<void>("set_cover", { uid, bytes: Array.from(new Uint8Array(await file.arrayBuffer())) }),
  sync: () => invoke<void>("sync_whakoom"),
  import: (dryRun: boolean) => invoke<Report>("import_whakoom", { dryRun }),
  users: () => invoke<string[]>("list_users"),
  addUser: (email: string, password: string) => invoke<void>("add_user", { email, password }),
  removeUser: (email: string) => invoke<void>("remove_user", { email }),
  copyToWeb: () => invoke<string>("copy_to_web"),
  exportBundle: () => invoke<string>("export_bundle"),
};
