import type { GlobalThemeOverrides } from 'naive-ui'

const FONT_SANS =
  "'Inter', -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Noto Sans SC', 'Segoe UI', Roboto, 'Microsoft YaHei', sans-serif"
const FONT_MONO =
  "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"

export const lightOverrides: GlobalThemeOverrides = {
  common: {
    primaryColor: '#4f46e5',
    primaryColorHover: '#4338ca',
    primaryColorPressed: '#3730a3',
    primaryColorSuppl: '#6366f1',
    infoColor: '#0ea5e9',
    successColor: '#10b981',
    warningColor: '#f59e0b',
    errorColor: '#ef4444',
    borderRadius: '8px',
    borderRadiusSmall: '6px',
    bodyColor: '#f8fafc',
    cardColor: '#ffffff',
    modalColor: '#ffffff',
    popoverColor: '#ffffff',
    tableColor: '#ffffff',
    borderColor: 'rgba(15, 23, 42, 0.1)',
    dividerColor: 'rgba(15, 23, 42, 0.08)',
    fontFamily: FONT_SANS,
    fontFamilyMono: FONT_MONO,
  },
  Layout: {
    color: '#f8fafc',
    headerColor: '#ffffff',
    siderColor: '#ffffff',
    headerBorderColor: 'rgba(15, 23, 42, 0.08)',
    siderBorderColor: 'rgba(15, 23, 42, 0.08)',
  },
  Card: {
    borderRadius: '12px',
    borderColor: 'rgba(15, 23, 42, 0.08)',
    color: '#ffffff',
    paddingMedium: '18px 20px',
    titleFontWeight: '600',
    titleFontSizeMedium: '15px',
  },
  Menu: {
    borderRadius: '8px',
    itemHeight: '40px',
    itemColorActive: 'rgba(79, 70, 229, 0.1)',
    itemColorActiveHover: 'rgba(79, 70, 229, 0.14)',
    itemTextColorActive: '#4f46e5',
    itemTextColorActiveHover: '#4338ca',
    itemIconColorActive: '#4f46e5',
    itemIconColorActiveHover: '#4338ca',
  },
  DataTable: {
    thColor: '#f8fafc',
    thTextColor: '#475569',
    thFontWeight: '600',
    tdColorHover: 'rgba(79, 70, 229, 0.03)',
    tdColorStriped: 'rgba(15, 23, 42, 0.015)',
    borderColor: 'rgba(15, 23, 42, 0.07)',
  },
  Button: {
    borderRadiusMedium: '8px',
    borderRadiusSmall: '6px',
    fontWeight: '500',
  },
  Tabs: {
    tabFontWeightActive: '600',
  },
  Modal: {
    borderRadius: '12px',
  },
  Tag: {
    borderRadius: '6px',
  },
}

export const darkOverrides: GlobalThemeOverrides = {
  common: {
    primaryColor: '#818cf8',
    primaryColorHover: '#a5b4fc',
    primaryColorPressed: '#6366f1',
    primaryColorSuppl: '#6366f1',
    infoColor: '#38bdf8',
    successColor: '#34d399',
    warningColor: '#fbbf24',
    errorColor: '#f87171',
    borderRadius: '8px',
    borderRadiusSmall: '6px',
    bodyColor: '#0b1120',
    cardColor: '#111827',
    modalColor: '#111827',
    popoverColor: '#1e293b',
    tableColor: '#111827',
    borderColor: 'rgba(148, 163, 184, 0.14)',
    dividerColor: 'rgba(148, 163, 184, 0.1)',
    fontFamily: FONT_SANS,
    fontFamilyMono: FONT_MONO,
  },
  Layout: {
    color: '#0b1120',
    headerColor: '#0f172a',
    siderColor: '#0f172a',
    headerBorderColor: 'rgba(148, 163, 184, 0.12)',
    siderBorderColor: 'rgba(148, 163, 184, 0.12)',
  },
  Card: {
    borderRadius: '12px',
    borderColor: 'rgba(148, 163, 184, 0.12)',
    color: '#111827',
    paddingMedium: '18px 20px',
    titleFontWeight: '600',
    titleFontSizeMedium: '15px',
  },
  Menu: {
    borderRadius: '8px',
    itemHeight: '40px',
    itemColorActive: 'rgba(129, 140, 248, 0.15)',
    itemColorActiveHover: 'rgba(129, 140, 248, 0.2)',
    itemTextColorActive: '#a5b4fc',
    itemTextColorActiveHover: '#c7d2fe',
    itemIconColorActive: '#a5b4fc',
    itemIconColorActiveHover: '#c7d2fe',
  },
  DataTable: {
    thColor: '#162033',
    thTextColor: '#94a3b8',
    thFontWeight: '600',
    tdColor: '#111827',
    tdColorHover: 'rgba(129, 140, 248, 0.06)',
    tdColorStriped: 'rgba(148, 163, 184, 0.025)',
    borderColor: 'rgba(148, 163, 184, 0.1)',
  },
  Button: {
    borderRadiusMedium: '8px',
    borderRadiusSmall: '6px',
    fontWeight: '500',
  },
  Tabs: {
    tabFontWeightActive: '600',
  },
  Modal: {
    borderRadius: '12px',
  },
  Tag: {
    borderRadius: '6px',
  },
}
