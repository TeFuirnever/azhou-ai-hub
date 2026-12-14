window.__ModuleLoader__.load({
  id: '@local/azhou-workbench-preview',
  factory(require) {
    const React = require('react')
    const locale = 'azhouWorkbenchPreview'
    function Reading({ useProjection, t }) {
      const current = useProjection('azhouWorkbenchPreview')
      if (!current) return null
      return React.createElement('span', { 'data-azhou-turn': '' },
        t(current.output === undefined ? 'elapsed' : 'measured', current))
    }
    return {
      inject: ['slots', 'locale'],
      apply(ctx) {
        ctx.effect(() => ctx.locale.register(locale, {
          en: { elapsed: 'Last turn: {turn_ms} ms', measured: 'Last turn: {turn_ms} ms · {output} output tokens' },
          zh: { elapsed: '上轮 {turn_ms} 毫秒', measured: '上轮 {turn_ms} 毫秒 · 输出 {output} tokens' },
        }), 'azhou-workbench: locale')
        ctx.slots.inject('conversation.composer.dock', () => ctx.slots.register({
          name: 'conversation.composer.dock', id: 'azhou-workbench-preview', order: 5, locale,
        }, Reading))
      },
    }
  },
})
