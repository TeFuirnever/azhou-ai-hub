import { esc, textUnits } from '../shared/utils.mjs';

import { meetsDesktopReadabilityFloor } from '../shared/desktop-readability.mjs';
import { legendFootprint, measureLegend, resolveLegend } from '../shared/legend.mjs';
import { nodeTextFit, fittedNodeFontSize } from '../shared/text-fit.mjs';
import { translateMessage as i18nText } from '../shared/i18n.mjs';
import { changeEdgeLabelExtraWidth, changeLegendEntries, changeNodeAttrs, changeReviewFor, changeStrokeVar, isChangeMarked } from '../shared/change-marks.mjs';

import { DEFAULT_ER_GRID, bandedLayout, entityHeight, erGridLayout, resolveEntityPos, resolvedEntityWidth } from './grid.mjs';
import { asArray } from '../shared/geometry.mjs';

export function createErdLayout({ er, template, sourceEvidence, discoverFixes }) {
  function renderableRelationship(relationship) {
    return entities.has(relationship.from) && entities.has(relationship.to);
  }

  function attributeTypeText(attribute) {
    if (!attribute.type) return '';
    return attribute.previousType ? `${attribute.previousType} \u2192 ${attribute.type}` : attribute.type;
  }

  function entityHeader(entity) {
    const titleInset = 30;
    const titleWidth = entity.width - titleInset - layout.padX;
    const labelFont = fittedNodeFontSize(entity.label, titleWidth + nodeTextFit.horizontalPadding, layout.headerFont, layout.headerFontMinimum);
    const labelWidth = textUnits(entity.label) * labelFont * nodeTextFit.widthFactor;
    if (labelWidth > titleWidth) {
      return { problem: true, titleWidth, requiredEntityWidth: Math.ceil(titleInset + labelWidth + layout.padX) };
    }




    const leftEdge = entity.x + titleInset;
    const rightEdge = leftEdge + titleWidth;
    const labelX = Math.round(Math.min(Math.max(entity.x + entity.width / 2, leftEdge + labelWidth / 2), rightEdge - labelWidth / 2) * 10) / 10;
    return { labelFont, labelY: 19, labelX };
  }

  function attributeNameX(entity, diffGutter = entityDiffGutter(entity)) {
    return entity.x + layout.padX + diffGutter + keyColumnWidth(entity);
  }

  function attributeNameFont(entity, attribute, typeText, nameX) {
    const typeSpace = typeText ? textUnits(typeText) * layout.typeFont * nodeTextFit.widthFactor : 0;
    const available = Math.max(40, entity.x + entity.width - layout.padX - typeSpace - (typeSpace ? 8 : 0) - nameX);
    return fittedNodeFontSize(
      attribute.name,
      available + nodeTextFit.horizontalPadding,
      layout.rowFont,
      layout.rowFontMinimum,
    );
  }

  function minimumErSourceTextPx({ entities, domainGroups }) {
    let minimumFont = domainGroups.length ? DOMAIN_CAPTION_FONT : Infinity;
    if (relationships.filter(renderableRelationship).some(relationship => relationship.label)) minimumFont = Math.min(minimumFont, RELATIONSHIP_LABEL_FONT);
    for (const table of entities.values()) {

      minimumFont = Math.min(minimumFont, entityHeader(table).labelFont ?? Infinity);
      const nameX = attributeNameX(table);
      for (const attribute of table.attributes) {
        const typeText = attributeTypeText(attribute);
        minimumFont = Math.min(minimumFont, attributeNameFont(table, attribute, typeText, nameX));
        if (typeText) minimumFont = Math.min(minimumFont, layout.typeFont);
        if (keyRoles(attribute).length) minimumFont = Math.min(minimumFont, layout.keyFont);
        if (isChangeMarked(attribute)) minimumFont = Math.min(minimumFont, ROW_CHANGE_BADGE_FONT);
      }
    }
    return minimumFont;
  }

  const grid = erGridLayout(er);
  const qualityProfile = process.env.ARCHIFY_QUALITY_PROFILE || er.meta?.quality_profile;
  const showcaseQuality = qualityProfile === 'showcase';
  const readerMinimumTextPx = 7.5;
  const ENTITY_OVERLAP_PADDING = 0;

  const layout = {
    margin: 24,
    legendH: 34,
    padX: 12,
    keyWidth: 30,
    keyFont: 9,
    headerFont: 13,
    headerFontMinimum: 10,
    rowFont: 11,
    rowFontMinimum: 9,
    typeFont: 10.5,
    typeFontMinimum: 9,
    minRelationshipLength: 24,
  };

  const KEY_ACCENT = { pk: 't-database', fk: 't-messagebus', uk: 't-muted' };


  const KEY_BADGE_W = 22;
  const KEY_BADGE_GAP = 3;
  const KEY_BADGE_INSET = 2;
  const DOMAIN_CAPTION_FONT = 9;
  const ROW_CHANGE_BADGE_FONT = 9;





  const KEY_ROLE_GAP = 5;

  function keyRoles(attribute) {
    const key = attribute?.key;
    const roles = typeof key === 'string' ? [key] : asArray(key);
    return [...new Set(roles)];
  }



  function keyGlyphWidth(roles) {
    if (!roles.length) return 0;
    return roles.length * KEY_BADGE_W + (roles.length - 1) * KEY_BADGE_GAP - KEY_BADGE_INSET;
  }



  function keyColumnWidth(entity) {
    const widest = asArray(entity?.attributes)
      .reduce((max, attribute) => Math.max(max, keyGlyphWidth(keyRoles(attribute))), 0);

    return Math.max(layout.keyWidth, widest ? widest + KEY_ROLE_GAP : 0);
  }



  function renderKeyBadge(role, x, baseline) {
    return `<rect x="${x}" y="${baseline - 10}" width="${KEY_BADGE_W}" height="13" rx="3" class="er-key-badge" data-er-badge="${esc(role)}"/><text data-detail="context" x="${x + KEY_BADGE_W / 2}" y="${baseline}" class="${KEY_ACCENT[role] || 't-muted'}" font-size="${layout.keyFont}" font-weight="600">${esc(role.toUpperCase())}</text>`;
  }

  function renderKeyGlyphs(attribute, x0, baseline) {
    return keyRoles(attribute)
      .map((role, index) => renderKeyBadge(role, x0 - KEY_BADGE_INSET + index * (KEY_BADGE_W + KEY_BADGE_GAP), baseline))
      .join('');
  }




  const metrics = grid ?? DEFAULT_ER_GRID;



  const gridOwnsGeometry = grid
    && !asArray(er.entities).some((entity) => Array.isArray(entity.pos))
    && !asArray(er.relationships).some((relationship) => relationship.via?.length || relationship.labelAt
      || (relationship.route && relationship.route !== 'auto')
      || relationship.channelX !== undefined || relationship.channelY !== undefined);
  const autoGridGeometry = gridOwnsGeometry && !Array.isArray(er.meta?.viewBox);

  function rowTextWidth(attribute) {
    const nameWidth = textUnits(attribute.name) * nodeTextFit.widthFactor * layout.rowFont;
    const typeWidth = textUnits(attributeTypeText(attribute)) * nodeTextFit.widthFactor * layout.typeFont;
    return nameWidth + (typeWidth ? typeWidth + 8 : 0);
  }

  function entityDiffGutter(entity) {
    return asArray(entity.attributes).some(isChangeMarked) ? 18 : 0;
  }

  function rowInsets(entity) {
    return layout.padX * 2 + entityDiffGutter(entity) + keyColumnWidth(entity);
  }

  const measuredEntities = asArray(er.entities).map((entity) => {
    const attributes = asArray(entity.attributes);
    const baseWidth = resolvedEntityWidth(entity, grid);
    let width = baseWidth;
    if (autoGridGeometry && er.layout?.entityW === undefined && entity.width === undefined) {
      const widestRow = attributes.reduce((max, attribute) => Math.max(max, rowTextWidth(attribute)), 0);
      width = Math.max(baseWidth, Math.ceil(widestRow + rowInsets(entity)));
    }
    return {
      ...entity,
      attributes,
      width,
      height: entityHeight({ ...entity, attributes }, grid ?? DEFAULT_ER_GRID),
    };
  });




  const RELATIONSHIP_LABEL_FONT = 9;




  const RELATIONSHIP_LABEL_ADVANCE = 0.62;
  const relationshipLabelWidth = (label, relationship = null) => Math.max(30, textUnits(label) * RELATIONSHIP_LABEL_FONT * RELATIONSHIP_LABEL_ADVANCE + 10) + changeEdgeLabelExtraWidth(relationship);








  const LABEL_GLYPH_CLEARANCE = 24 + 4;
  function labelColumnGaps() {
    if (!autoGridGeometry) return null;
    const rawEntities = asArray(er.entities);
    const rawRelationships = asArray(er.relationships);
    const byId = new Map(rawEntities.map((entity) => [entity.id, entity]));
    const gaps = new Map();
    for (const relationship of rawRelationships) {
      if (!relationship.label) continue;
      const from = byId.get(relationship.from);
      const to = byId.get(relationship.to);
      if (![from?.col, to?.col].every(Number.isInteger) || Math.abs(from.col - to.col) !== 1) continue;
      const gap = Math.min(from.col, to.col);
      const demand = Math.ceil(relationshipLabelWidth(relationship.label, relationship) + LABEL_GLYPH_CLEARANCE * 2);
      gaps.set(gap, Math.max(gaps.get(gap) || 0, demand));
    }
    return gaps.size ? gaps : null;
  }

  const bands = grid ? bandedLayout(measuredEntities, grid, { columnGaps: labelColumnGaps() }) : null;

  function placeEntities(tables, bands) {
    return new Map(tables.map((entity) => {
      const [x, y] = resolveEntityPos(entity, grid, bands);
      return [entity.id, { ...entity, x, y, cx: x + entity.width / 2, cy: y + entity.height / 2 }];
    }));
  }

  const entities = placeEntities(measuredEntities, bands);
  const relationships = asArray(er.relationships);










  const DOMAIN_PAD_X = 12;
  const DOMAIN_PAD_TOP = 18;
  const DOMAIN_PAD_BOTTOM = 8;
  const DOMAIN_CAPTION_GAP = 4;





  function gridRunIsContiguous(members) {
    const cols = members.map((entity) => entity.col);
    const rows = members.map((entity) => entity.row);
    const cells = new Set(members.map((entity) => `${entity.row}:${entity.col}`));
    if (cells.size !== members.length) return false;
    const box = (Math.max(...cols) - Math.min(...cols) + 1) * (Math.max(...rows) - Math.min(...rows) + 1);
    return cells.size === box;
  }





  function placedByGrid(entity) {
    return Number.isInteger(entity.row) && Number.isInteger(entity.col)
      && !(Array.isArray(entity.pos) && entity.pos.length === 2);
  }

  const domainGroups = (() => {
    const byTag = new Map();
    for (const entity of entities.values()) {
      if (!entity.tag) continue;
      if (!byTag.has(entity.tag)) byTag.set(entity.tag, []);
      byTag.get(entity.tag).push(entity);
    }
    const groups = [];
    for (const [tag, members] of byTag) {
      if (!members.every(placedByGrid)) continue;
      if (!gridRunIsContiguous(members)) continue;
      groups.push({ tag, members });
    }
    return groups;
  })();





  const unlabelableDomains = (() => {
    const banded = new Set(domainGroups.map((group) => group.tag));
    const byTag = new Map();
    for (const entity of entities.values()) {
      if (!entity.tag || banded.has(entity.tag)) continue;
      if (!byTag.has(entity.tag)) byTag.set(entity.tag, []);
      byTag.get(entity.tag).push(entity);
    }
    return [...byTag.entries()].map(([tag, members]) => {
      const gridPlaced = members.every(placedByGrid);


      const sharedCell = gridPlaced
        && new Set(members.map((entity) => `${entity.row}:${entity.col}`)).size !== members.length;
      return {
        tag,
        members,
        reason: sharedCell ? 'shared-cell' : gridPlaced ? 'scattered' : 'no-grid',
        offGrid: members.filter((entity) => !placedByGrid(entity)).map((entity) => entity.id),
      };
    });
  })();



  function domainBandBox(members) {
    const minX = Math.min(...members.map((entity) => entity.x));
    const minY = Math.min(...members.map((entity) => entity.y));
    const maxX = Math.max(...members.map((entity) => entity.x + entity.width));
    const maxY = Math.max(...members.map((entity) => entity.y + entity.height));
    return {
      x: minX - DOMAIN_PAD_X,
      y: minY - DOMAIN_PAD_TOP,
      width: maxX - minX + DOMAIN_PAD_X * 2,
      height: maxY - minY + DOMAIN_PAD_TOP + DOMAIN_PAD_BOTTOM,
    };
  }

  function domainBandCaption(box) {
    return { x: box.x + 10, y: box.y + 13 };
  }

  function domainCaptionRect(box, tag) {
    return {
      x: domainBandCaption(box).x - 2,
      y: box.y - 7,
      width: Math.ceil(textUnits(tag) * (DOMAIN_CAPTION_FONT * nodeTextFit.widthFactor + 0.8) + 14),
      height: 15,
    };
  }

  function rectContains(outer, inner) {
    return inner.x >= outer.x && inner.y >= outer.y
      && inner.x + inner.width <= outer.x + outer.width
      && inner.y + inner.height <= outer.y + outer.height;
  }




  const DOMAIN_HUES = ['database', 'frontend', 'backend', 'cloud', 'messagebus', 'security'];
  const domainHue = new Map();
  for (const entity of entities.values()) {
    if (entity.tag && !domainHue.has(entity.tag)) domainHue.set(entity.tag, DOMAIN_HUES[domainHue.size % DOMAIN_HUES.length]);
  }
  const hueClassOf = (tag) => `er-hue-${(tag && domainHue.get(tag)) || 'database'}`;

  function renderDomainBands() {
    if (!domainGroups.length) return '';
    return domainGroups.map(({ tag, members }) => {
      const box = domainBandBox(members);
      const caption = domainBandCaption(box);
      const pill = domainCaptionRect(box, tag);
      return `        <g data-domain-band="${esc(tag)}" class="${hueClassOf(tag)}">
          <rect x="${box.x}" y="${box.y}" width="${box.width}" height="${box.height}" rx="12" class="c-lane er-band" stroke-width="1"/>
          <rect x="${pill.x}" y="${pill.y}" width="${pill.width}" height="${pill.height}" rx="7.5" class="c-mask"/>
          <rect x="${pill.x}" y="${pill.y}" width="${pill.width}" height="${pill.height}" rx="7.5" class="er-band-pill"/>
          <text data-domain-label="" x="${caption.x + 5}" y="${box.y + 3.6}" class="t-muted er-band-label" font-size="${DOMAIN_CAPTION_FONT}" font-weight="700">${esc(tag)}</text>
        </g>`;
    }).join('\n');
  }

  const entitySteps = new Map();
  for (const [index, relationship] of relationships.entries()) {
    if (!entitySteps.has(relationship.from)) entitySteps.set(relationship.from, index);
    if (!entitySteps.has(relationship.to)) entitySteps.set(relationship.to, index + 1);
  }
  for (const [index, entity] of asArray(er.entities).entries()) {
    if (!entitySteps.has(entity.id)) entitySteps.set(entity.id, index);
  }






  function cardinalityOf(relationship, endpoint) {
    const value = endpoint === 'from' ? relationship.fromCardinality : relationship.toCardinality;
    if (value === 'one' || value === 'many') return value;
    return endpoint === 'from' ? 'many' : 'one';
  }

  function optionalOf(relationship, endpoint) {
    return (endpoint === 'from' ? relationship.fromOptional : relationship.toOptional) === true;
  }






  function markerStyleOf(relationship) {
    if (relationship.identifying === false) return 'dashed';
    return relationship.variant ?? 'default';
  }

  function cardinalityMarkerId(relationship, endpoint) {
    const cardinality = cardinalityOf(relationship, endpoint);
    const optional = optionalOf(relationship, endpoint) ? '-optional' : '';
    const change = changeStrokeVar(relationship) ? `-change-${relationship.change}` : '';
    return `er-${cardinality}${optional}-${endpoint === 'from' ? 'start' : 'end'}${change}`;
  }















  const MARKER_GLYPH_WIDTH = 24;
  const MARKER_TOE_X = 22;
  const MARKER_APEX_X = 8;
  const MARKER_CIRCLE_X = 3.5;


  const MARKER_HEIGHT = 14;
  const MARKER_STROKE_WIDTH = 1.75;


  function cardinalityGlyphParts({ cardinality, optional, mirror = false }) {
    const flip = (x) => (mirror ? MARKER_TOE_X - x : x);
    const parts = [];
    if (cardinality === 'many') {
      parts.push(`<path d="M ${flip(MARKER_APEX_X)} 8 L ${flip(MARKER_TOE_X)} 1 M ${flip(MARKER_APEX_X)} 8 L ${flip(MARKER_TOE_X)} 8 M ${flip(MARKER_APEX_X)} 8 L ${flip(MARKER_TOE_X)} 15"/>`);
    } else if (cardinality === 'one') {
      parts.push(`<path d="M ${flip(17)} 1 L ${flip(17)} 15"/>`);
    }
    if (optional) {



      parts.push(`<circle cx="${flip(MARKER_CIRCLE_X)}" cy="8" r="2.6" class="c-mask"/>`);
      parts.push(`<circle cx="${flip(MARKER_CIRCLE_X)}" cy="8" r="2.6"/>`);
    }
    return parts;
  }

  function cardinalityMarkerMarkup(id, { cardinality, optional, mirror, strokeVar = '--text-muted' }) {
    const refX = mirror ? 0 : MARKER_TOE_X;
    return `          <marker id="${esc(id)}" markerWidth="${MARKER_GLYPH_WIDTH}" markerHeight="18" refX="${refX}" refY="8" orient="auto" markerUnits="userSpaceOnUse" class="a-default" style="stroke: var(${strokeVar})" stroke-width="${MARKER_STROKE_WIDTH}">
            ${cardinalityGlyphParts({ cardinality, optional, mirror }).join('\n            ')}
          </marker>`;
  }

  function renderCardinalityDefs() {
    const used = new Set();
    for (const relationship of relationships) {
      used.add(`${cardinalityOf(relationship, 'from')}|${optionalOf(relationship, 'from')}|start`);
      used.add(`${cardinalityOf(relationship, 'to')}|${optionalOf(relationship, 'to')}|end`);
    }
    const ids = [];
    for (const cardinality of ['one', 'many']) {
      for (const optional of [false, true]) {
        for (const end of ['start', 'end']) {
          ids.push({ id: `er-${cardinality}${optional ? '-optional' : ''}-${end}`, cardinality, optional, mirror: end === 'start', key: `${cardinality}|${optional}|${end}` });
        }
      }
    }
    const markup = ids.filter((entry) => used.has(entry.key))
      .map((entry) => cardinalityMarkerMarkup(entry.id, entry));
    const changed = new Map();
    for (const relationship of relationships) {
      const strokeVar = changeStrokeVar(relationship);
      if (!strokeVar) continue;
      for (const endpoint of ['from', 'to']) {
        const id = cardinalityMarkerId(relationship, endpoint);
        if (changed.has(id)) continue;
        changed.set(id, cardinalityMarkerMarkup(id, {
          cardinality: cardinalityOf(relationship, endpoint),
          optional: optionalOf(relationship, endpoint),
          mirror: endpoint === 'from',
          strokeVar,
        }));
      }
    }
    markup.push(...changed.values());
    if (!markup.length) return '';
    return `\n          <!-- Cardinality symbols -->\n${markup.join('\n')}`;
  }





  const LEGEND_CATALOG = ['pk', 'fk', 'uk', 'one', 'many', 'optional']
    .map((kind) => ({ kind, label: i18nText(er.meta.locale, `legend.erd.${kind}`), interactive: false }));
  const KEY_KINDS = new Set(['pk', 'fk', 'uk']);



  function relationshipEnds(relationship) {
    const ends = new Set([cardinalityOf(relationship, 'from'), cardinalityOf(relationship, 'to')]);
    if (optionalOf(relationship, 'from') || optionalOf(relationship, 'to')) ends.add('optional');
    return [...ends];
  }

  const presentKinds = new Set();
  for (const entity of entities.values()) {
    for (const attribute of entity.attributes) {
      for (const role of keyRoles(attribute)) presentKinds.add(role);
    }
  }
  for (const relationship of relationships) {
    for (const kind of relationshipEnds(relationship)) presentKinds.add(kind);
  }



  const LEGEND_BASELINE_GAP = 16;
  const LEGEND_FONT_SIZE = 10;
  const LEGEND_KEY_SWATCH = 22;
  const LEGEND_END_SWATCH = 30;


  const LEGEND_GROUP_LEAD = 10;






  const entitiesWithChangedColumns = new Set(
    [...entities.values()]
      .filter((entity) => asArray(entity.attributes).some((attribute) => attribute.change && attribute.change !== 'unchanged'))
      .map((entity) => entity.id),
  );
  const changeReview = changeReviewFor({
    nodes: [...entities.values()].map((entity) => (
      entity.change || !entitiesWithChangedColumns.has(entity.id) ? entity : { ...entity, change: 'modified' }
    )),
    edges: relationships,
  });

  function entityChangeAttrs(entity) {
    if (!entity.change && entitiesWithChangedColumns.has(entity.id)) {
      return `${entity.emphasis === true ? ' data-emphasis=""' : ''} data-change-context="neighbour"`;
    }
    return changeNodeAttrs(changeReview, entity);
  }

  const erLegendEntries = [
    ...resolveLegend(er.meta?.legend, LEGEND_CATALOG, presentKinds).map((entry, index, all) => {
      const isKey = KEY_KINDS.has(entry.kind);
      const lead = !isKey && index > 0 && KEY_KINDS.has(all[index - 1].kind) ? LEGEND_GROUP_LEAD : 0;
      return {
        ...entry,
        lead,
        swatchWidth: (isKey ? LEGEND_KEY_SWATCH : LEGEND_END_SWATCH) + lead,
        trailingWidth: Math.ceil(textUnits(entry.label) * 2 * 0.62),
      };
    }),
    ...changeLegendEntries(changeReview, er.meta?.legend, er.meta.locale).map((entry) => ({ ...entry, lead: 0, trailingWidth: Math.ceil(textUnits(entry.label) * 2 * 0.62) })),
  ];




  function legendLayout(width, height, { obstacles = [], unfit = 'error', contentBottom, canRemoveViewBox } = {}) {
    return {
      x: layout.margin,
      fixedViewBox: er.meta?.viewBox,
      qualityProfile: er.meta?.quality_profile,
      canRemoveViewBox,
      baselineY: height - LEGEND_BASELINE_GAP,
      width: width - layout.margin * 2,
      fontSize: LEGEND_FONT_SIZE,
      minTitleY: contentBottom + 8,
      obstacles,
      unfit,
      diagramType: 'erd',
    };
  }





  function sizeAutoCanvas(initialWidth, maxY) {
    let width = initialWidth;
    let footprint = legendFootprint(erLegendEntries, { width: Math.max(1, width - layout.margin * 2) });
    if (footprint.minWidth > width - layout.margin * 2) {
      width = Math.ceil(footprint.minWidth + layout.margin * 2);
      footprint = legendFootprint(erLegendEntries, { width: width - layout.margin * 2 });
    }
    let height = Math.ceil(maxY + layout.margin + layout.legendH + footprint.extraHeight);


    for (let attempt = 0; attempt < 4; attempt += 1) {
      if (measureLegend(erLegendEntries, legendLayout(width, height, { unfit: 'hide', contentBottom: maxY }))) break;
      height += layout.legendH;
    }
    return [width, height];
  }

  function autoViewBox(tables, domainGroups = [], domainCaptions = []) {
    const maxX = Math.max(0, ...tables.map((entity) => entity.x + entity.width));
    const maxY = Math.max(0, ...tables.map((entity) => entity.y + entity.height));
    const base = sizeAutoCanvas(Math.ceil(maxX + layout.margin), maxY);
    if (!showcaseQuality || !domainGroups.length) return base;
    const domainRight = Math.max(
      base[0],
      ...domainGroups.map(({ members }) => Math.ceil(domainBandBox(members).x + domainBandBox(members).width + 4)),
      ...domainCaptions.map((caption) => Math.ceil(caption.x + caption.width + layout.margin)),
    );
    if (domainRight <= base[0]) return base;
    const grown = sizeAutoCanvas(domainRight, maxY);
    return meetsDesktopReadabilityFloor(grown, minimumErSourceTextPx({ entities, domainGroups }), readerMinimumTextPx)
      ? grown : base;
  }





  function layoutScene(measuredEntities, bands, entities, domainGroups) {
    const domainCaptions = domainGroups.map(({ tag, members }) => domainCaptionRect(domainBandBox(members), tag));
    return {
      measuredEntities,
      bands,
      entities,
      domainGroups,
      domainCaptions,
      viewBox: er.meta?.viewBox ?? autoViewBox([...entities.values()], domainGroups, domainCaptions),
    };
  }

  const scene = layoutScene(measuredEntities, bands, entities, domainGroups);
  const { viewBox } = scene;
  return { grid, qualityProfile, showcaseQuality, readerMinimumTextPx, ENTITY_OVERLAP_PADDING, layout, KEY_ACCENT, KEY_BADGE_W, KEY_BADGE_GAP, KEY_BADGE_INSET, DOMAIN_CAPTION_FONT, ROW_CHANGE_BADGE_FONT, KEY_ROLE_GAP, keyRoles, keyGlyphWidth, keyColumnWidth, renderKeyBadge, renderKeyGlyphs, metrics, gridOwnsGeometry, autoGridGeometry, rowTextWidth, entityDiffGutter, rowInsets, measuredEntities, RELATIONSHIP_LABEL_FONT, RELATIONSHIP_LABEL_ADVANCE, relationshipLabelWidth, LABEL_GLYPH_CLEARANCE, labelColumnGaps, bands, placeEntities, entities, relationships, renderableRelationship, DOMAIN_PAD_X, DOMAIN_PAD_TOP, DOMAIN_PAD_BOTTOM, DOMAIN_CAPTION_GAP, gridRunIsContiguous, placedByGrid, domainGroups, unlabelableDomains, domainBandBox, domainBandCaption, domainCaptionRect, rectContains, DOMAIN_HUES, domainHue, hueClassOf, renderDomainBands, entitySteps, cardinalityOf, optionalOf, markerStyleOf, cardinalityMarkerId, MARKER_GLYPH_WIDTH, MARKER_TOE_X, MARKER_APEX_X, MARKER_CIRCLE_X, MARKER_HEIGHT, MARKER_STROKE_WIDTH, cardinalityGlyphParts, cardinalityMarkerMarkup, renderCardinalityDefs, LEGEND_CATALOG, KEY_KINDS, relationshipEnds, presentKinds, LEGEND_BASELINE_GAP, LEGEND_FONT_SIZE, LEGEND_KEY_SWATCH, LEGEND_END_SWATCH, LEGEND_GROUP_LEAD, entitiesWithChangedColumns, changeReview, entityChangeAttrs, erLegendEntries, legendLayout, sizeAutoCanvas, autoViewBox, layoutScene, scene, viewBox, attributeTypeText, entityHeader, attributeNameX, attributeNameFont, minimumErSourceTextPx };
}
