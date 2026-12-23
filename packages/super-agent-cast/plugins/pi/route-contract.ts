import type { ExtensionContext } from "@earendil-works/pi-coding-agent";

export type ExactRoute = Readonly<{ provider: string; model: string; label: string }>;

export function parseExactRoute(value: boolean | string | undefined): ExactRoute | undefined {
    if (typeof value !== "string" || value.length > 180 || /anthropic|claude/i.test(value)) return undefined;
    const split = value.indexOf("/");
    if (split < 1) return undefined;
    const provider = value.slice(0, split);
    const model = value.slice(split + 1);
    if (!/^[A-Za-z\d][A-Za-z\d._-]*$/.test(provider) ||
        !/^[A-Za-z\d][A-Za-z\d._:+/-]*$/.test(model)) return undefined;
    return { provider, model, label: value };
}

type RouteContext = Pick<ExtensionContext, "isProjectTrusted" | "modelRegistry" | "model" | "scopedModels">;

export function resolveExactRoute(route: ExactRoute, ctx: RouteContext) {
    try {
        if (!ctx.isProjectTrusted()) return undefined;
        const parsed = parseExactRoute(route.label);
        if (!parsed || parsed.provider !== route.provider || parsed.model !== route.model) return undefined;
        const model = ctx.modelRegistry.find(route.provider, route.model);
        if (!model || model.provider !== route.provider || model.id !== route.model ||
            (ctx.model?.provider === route.provider && ctx.model.id === route.model) ||
            model.api === "pi-virtual" || /anthropic|claude/i.test(model.api) ||
            (ctx.scopedModels.length && !ctx.scopedModels.some(({ model: allowed }) =>
                allowed.provider === route.provider && allowed.id === route.model)) ||
            !ctx.modelRegistry.hasConfiguredAuth(model)) return undefined;
        return model;
    } catch {
        return undefined;
    }
}
