import { NODE_COLLECTIONS } from './node-collections.mjs';
import { throwDiagnosticProblems } from './diagnostics.mjs';




export function collectExplanations(diagramType, diagram) {
  const collection = NODE_COLLECTIONS[diagramType];
  const nodes = collection && Array.isArray(diagram?.[collection]) ? diagram[collection] : [];
  const explanations = {};
  nodes.forEach((node) => {
    if (typeof node?.explanation !== 'string' || node.explanation.trim() === '') return;
    explanations[node.id] = node.explanation.trim();
  });
  return Object.keys(explanations).length ? explanations : null;
}

const RELATIONSHIP_COLLECTIONS = {
  architecture: 'connections',
  workflow: 'edges',
  sequence: 'messages',
  dataflow: 'flows',
  lifecycle: 'transitions',
  erd: 'relationships',
  class: 'relationships',
};





export function validateRelationshipIds(diagramType, diagram) {
  const collection = RELATIONSHIP_COLLECTIONS[diagramType];
  const relationships = collection && Array.isArray(diagram[collection]) ? diagram[collection] : [];
  const firstIndexById = new Map();
  const details = [];

  relationships.forEach(({ id }, index) => {
    if (id === undefined || id === null || id === '') return;
    if (firstIndexById.has(id)) {
      const path = `/${collection}/${index}/id`;
      details.push({
        code: 'relationship/duplicate-id',
        severity: 'error',
        message: `${path} duplicates relationship id ${JSON.stringify(id)}`,
        subject: { diagramType, collection, index, path },
        evidence: { id, firstPath: `/${collection}/${firstIndexById.get(id)}/id`, duplicatePath: path },
        supportedFixes: [`Set ${path} to a unique relationship id.`],
      });
    } else {
      firstIndexById.set(id, index);
    }
  });

  if (details.length) {
    throwDiagnosticProblems('Relationship identity validation failed', details.map(({ message }) => message), {
      diagnostics: details,
    });
  }
}



export function validateCrossCollectionContracts(diagramType, diagram) {
  validateRelationshipIds(diagramType, diagram);
  validatePayloadIdentity(diagramType, diagram);
}

const PAYLOAD_COLLECTIONS = { sequence: 'messages', dataflow: 'flows' };




export function validatePayloadIdentity(diagramType, diagram) {
  const collection = PAYLOAD_COLLECTIONS[diagramType];
  const relationships = collection && Array.isArray(diagram[collection]) ? diagram[collection] : [];
  const problems = [];
  const details = [];
  relationships.forEach((relationship, index) => {
    if (relationship?.payload === undefined) return;
    if (relationship.id === undefined || relationship.id === null || String(relationship.id).trim() === '') {
      const message = `/${collection}/${index}/payload requires /${collection}/${index}/id so the Viewer can resolve it`;
      problems.push(message);
      details.push({
        code: 'payload/missing-id',
        severity: 'error',
        message,
        subject: { diagramType, collection, index, path: `/${collection}/${index}/payload` },
        evidence: { from: relationship.from, to: relationship.to },
        supportedFixes: [`set /${collection}/${index}/id to a stable, unique relationship id`],
      });
    }
  });
  if (problems.length) {
    throwDiagnosticProblems('Payload identity validation failed', problems, {
      code: 'payload/missing-id',
      subject: { diagramType, collection },
      diagnostics: details,
    });
  }
}




export function collectPayloads(diagramType, diagram) {
  const collection = PAYLOAD_COLLECTIONS[diagramType];
  const relationships = collection && Array.isArray(diagram?.[collection]) ? diagram[collection] : [];
  const payloads = {};
  relationships.forEach((relationship) => {
    if (!relationship?.payload || typeof relationship.payload !== 'object') return;
    const role = diagramType === 'dataflow' ? 'flow' : relationship.variant === 'return' ? 'response' : 'request';
    payloads[relationship.id] = { role, ...relationship.payload };
  });
  return Object.keys(payloads).length ? payloads : null;
}
