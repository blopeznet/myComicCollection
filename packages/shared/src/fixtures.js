// Ediciones de ejemplo para tests (CMS, kiosko y paquete compartido).
export const EDITIONS = [
  { id: "e1", title: "Batman: Año Uno", publisher: "ECC Ediciones", format: "Tomo", format_detail: "Cartoné", edition_status: "Tomo único", is_single_volume: true, owned_count: 1, total_issues: 1, synopsis: "Origen del murciélago", notes: null, tags: ["favorito"], whakoom_url: "https://example.com/e1", cover_thumb: "covers/e1_thumb.jpg", cover_medium: "covers/e1_medium.jpg", cover_large: "covers/e1_large.jpg", authors: ["Frank Miller", "David Mazzucchelli"], locked_fields: ["synopsis"], issues: [] },
  { id: "e2", title: "Saga", publisher: "Panini", format: "Grapa", edition_status: "En curso", is_single_volume: false, owned_count: 2, total_issues: 5, synopsis: "Space opera", notes: "firmado", tags: [], cover_medium: "covers/e2_medium.jpg", authors: ["Brian K. Vaughan"], locked_fields: [], issues: [
    { position: 1, comic_id: "c1", issue_number: "#1", title: "Capítulo uno", owned: true, cover: "covers/issues/e2/001.jpg", locked_fields: [], updated_at: "t1" },
    { position: 2, comic_id: "c2", issue_number: "#2", title: "Capítulo dos", owned: true, cover: null, locked_fields: [], updated_at: "t1" } ] },
  { id: "e3", title: "Watchmen", publisher: "ECC Ediciones", format: "Tomo", is_single_volume: true, owned_count: 1, total_issues: 1, synopsis: "Superhéroes", tags: [], authors: ["Alan Moore"], locked_fields: [], issues: [] },
];
