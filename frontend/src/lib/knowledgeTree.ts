// Fungsi kecil untuk pohon basis pengetahuan: dokumen > bab > parent chunk > child chunk.
import type { ChapterNode, DocumentNode, EmbeddingStatus, KnowledgeTreeResponse, ParentNode } from './adminTypes';

export const documentKey = (doc: DocumentNode) => `${doc.domain}-${doc.source}`;

export const parentKey = (docKey: string, section: string, parentId: string) => `${docKey}-${section}-${parentId}`;

export const countParents = (chapters: ChapterNode[]) => chapters.flatMap((chapter) => chapter.parents).length;

export const countChildren = (chapters: ChapterNode[]) =>
  chapters.flatMap((chapter) => chapter.parents).flatMap((parent) => parent.children).length;

export function findParent(tree: KnowledgeTreeResponse | null, key: string | null): ParentNode | null {
  for (const doc of tree?.documents ?? []) {
    for (const chapter of doc.chapters) {
      const parent = chapter.parents.find((item) => parentKey(documentKey(doc), chapter.section, item.parent_id) === key);
      if (parent) return parent;
    }
  }
  return null;
}

export const setChunkStatus = (tree: KnowledgeTreeResponse, childId: string, embedding_status: EmbeddingStatus) =>
  mapParents(tree, (parent) => ({
    ...parent,
    children: parent.children.map((child) => (child.id === childId ? { ...child, embedding_status } : child)),
  }));

/** Buang satu child chunk, beserta parent dan bab yang ikut kosong karenanya. */
export function removeChunk(tree: KnowledgeTreeResponse, childId: string, parentDeleted: boolean): KnowledgeTreeResponse {
  const { summary, ...rest } = mapParents(tree, (parent) => {
    const children = parent.children.filter((child) => child.id !== childId);
    if (children.length === parent.children.length) return parent;
    return parentDeleted ? null : { ...parent, children };
  });
  return {
    ...rest,
    summary: {
      ...summary,
      total_children: summary.total_children - 1,
      total_parents: summary.total_parents - (parentDeleted ? 1 : 0),
    },
  };
}

/** Salinan pohon dengan setiap parent diganti hasil `change`; null membuang parent itu. */
function mapParents(
  tree: KnowledgeTreeResponse,
  change: (parent: ParentNode) => ParentNode | null,
): KnowledgeTreeResponse {
  return {
    ...tree,
    documents: tree.documents.map((doc) => ({
      ...doc,
      chapters: doc.chapters
        .map((chapter) => ({ ...chapter, parents: chapter.parents.map(change).filter((parent) => parent !== null) }))
        .filter((chapter) => chapter.parents.length > 0),
    })),
  };
}
