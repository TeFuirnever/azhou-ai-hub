import { escapeHtml as esc, resolveLocale, translateMessage } from './i18n.mjs';


export function svgRootAttrs(meta, explicitQualityProfile, envQualityProfile = process.env.ARCHIFY_QUALITY_PROFILE) {

  const animation = ' data-animation="trace"';
  const preset = ` data-preset="${esc(meta.visual_preset || 'classic')}"`;
  const engineeringProfile = meta.engineering_profile
    ? ` data-engineering-profile="${esc(meta.engineering_profile)}"`
    : '';


  const parentHrefRaw = meta.parentHref != null ? String(meta.parentHref).trim() : '';
  const parentHref = parentHrefRaw && isSiblingHtmlHref(parentHrefRaw)
    ? ` data-parent-href="${esc(parentHrefRaw)}"`
    : '';
  const requestedProfile = explicitQualityProfile || envQualityProfile || meta.quality_profile;
  const qualityProfile = requestedProfile === 'showcase' ? 'showcase' : 'standard';
  const advisory = requestedProfile ? '' : ' data-quality-gates="advisory"';
  return `role="img" lang="${esc(resolveLocale(meta.locale))}" aria-labelledby="archify-diagram-title archify-diagram-description"${animation}${preset}${engineeringProfile}${parentHref} data-quality-profile="${esc(qualityProfile)}"${advisory}`;
}




export function svgAccessibleText(meta, kind) {
  const description = meta.subtitle || translateMessage(meta.locale, `diagram.description.${kind}`);
  return `        <title id="archify-diagram-title">${esc(meta.title)}</title>\n        <desc id="archify-diagram-description">${esc(description)}</desc>`;
}

export function animateAttr(meta, kind, step) {



  const safeStep = Number.isFinite(step) && step >= 0 ? Math.min(12, Math.floor(step)) : 0;
  return ` data-animate="${kind}" style="--step:${safeStep}"`;
}









export function isSiblingHtmlHref(value) {
  if (typeof value !== 'string') return false;
  const href = value.trim();
  if (!href || href.length > 512) return false;
  return /^[A-Za-z0-9][A-Za-z0-9._-]*\.html(?:\?[A-Za-z0-9._~/=&%+!?$-]*)?(?:#[A-Za-z0-9._~/=&%+!?$-]*)?$/.test(href);
}





export function normalizeDrilldowns(raw) {
  if (!Array.isArray(raw) || raw.length === 0) return [];
  return raw
    .map((entry) => {
      if (!entry || typeof entry !== 'object') return null;
      const href = entry.href != null ? String(entry.href).trim() : '';
      const label = entry.label != null ? String(entry.label).trim() : '';
      if (!href || !label || !isSiblingHtmlHref(href)) return null;
      const out = { href, label };
      if (entry.diagram_type != null && String(entry.diagram_type).trim() !== '') {
        out.diagram_type = String(entry.diagram_type).trim();
      }
      return out;
    })
    .filter(Boolean);
}





export function resolveNodeDrilldowns(node = {}) {
  const fromArray = normalizeDrilldowns(node.drilldowns);
  if (fromArray.length) return fromArray;
  const href = node.href != null ? String(node.href).trim() : '';
  if (!isSiblingHtmlHref(href)) return [];
  const label = node.label != null && String(node.label).trim() !== ''
    ? String(node.label).trim()
    : href.replace(/\.html(?:[?#].*)?$/i, '');
  return [{ href, label }];
}





export function wrapSingleChildAnchor(markup, targets) {
  if (!Array.isArray(targets) || targets.length !== 1) return markup;
  const target = targets[0];
  if (!isSiblingHtmlHref(target.href)) return markup;
  return `<a class="archify-drilldown-link" data-archify-drilldown="1" href="${esc(target.href)}" aria-label="${esc(target.label)}">\n        ${markup}\n        </a>`;
}





export function renderDrilldownMark(box) {
  if (!box || !Number.isFinite(box.x) || !Number.isFinite(box.y) || !Number.isFinite(box.width) || !Number.isFinite(box.height)) {
    return '';
  }
  const mx = box.x + box.width - 11;
  const my = box.y + box.height - 11;
  return `<g class="archify-drilldown-mark" data-detail="fine" transform="translate(${mx} ${my})" aria-hidden="true">
          <circle r="6" class="archify-drilldown-mark-disc"/>
          <path d="M-1.8 -1.6 L2.4 0 L-1.8 1.6" fill="none" class="archify-drilldown-mark-arrow"/>
        </g>`;
}

export function focusNodeAttrs(id, label, metadata = {}, locale) {
  const optional = [
    ['data-node-kind', metadata.kind],
    ['data-node-sublabel', metadata.sublabel],
    ['data-node-tag', metadata.tag],
    ['data-node-context', metadata.context],
    ['data-node-brand', metadata.brand],
    ['data-node-brand-id', metadata.brandId],
    ['data-node-brand-status', metadata.brandStatus],
    ['data-node-brand-source', metadata.brandSource],
  ].filter(([, value]) => value !== undefined && value !== null && String(value).trim() !== '')
    .map(([name, value]) => ` ${name}="${esc(String(value))}"`)
    .join('');


  const drilldowns = resolveNodeDrilldowns({
    drilldowns: metadata.drilldowns,
    href: metadata.href,
    label,
  });
  const drilldownAttr = drilldowns.length
    ? ` data-node-drilldowns="${esc(JSON.stringify(drilldowns))}"`
    : '';
  const detail = [metadata.sublabel, metadata.context, metadata.brand]
    .filter((value) => value !== undefined && value !== null && String(value).trim() !== '')
    .join(', ');
  const aria = detail
    ? translateMessage(locale, 'node.focus.detail', { label, detail })
    : translateMessage(locale, 'node.focus', { label });
  return `id="node-${esc(id)}" data-node-id="${esc(id)}" data-node-label="${esc(label)}" tabindex="0" role="button" aria-label="${esc(aria)}" aria-pressed="false"${optional}${drilldownAttr}`;
}



export function focusNodeTitle(label, metadata = {}) {
  const parts = [label, metadata.sublabel, metadata.context, metadata.tag, metadata.brand]
    .filter((value) => value !== undefined && value !== null && String(value).trim() !== '');
  return `<title>${esc(parts.join(' · '))}</title>`;
}

export function focusEdgeAttrs(from, to, label, key, id) {
  const named = label ? ` data-edge-label="${esc(label)}"` : '';
  const keyed = key !== undefined && key !== null ? ` data-edge-key="${esc(String(key))}"` : '';
  const identified = id !== undefined && id !== null && String(id).trim() !== ''
    ? ` data-edge-id="${esc(String(id))}"`
    : '';
  return `data-edge-from="${esc(from)}" data-edge-to="${esc(to)}"${named}${keyed}${identified}`;
}
