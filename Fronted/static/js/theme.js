/* ==========================================================================
   THEME.JS — Motor de Theming Dinámico White-Label
   --------------------------------------------------------------------------
   Inyecta variables CSS en :root a partir de la configuración de cada
   complejo, calcula contraste legible automáticamente (YIQ/luminancia)
   y soporta modo claro / oscuro persistente.
   ========================================================================== */

(function (global) {
  'use strict';

  function hexToRgb(hex) {
    const clean = String(hex || '').replace('#', '').trim();
    const full = clean.length === 3
      ? clean.split('').map((c) => c + c).join('')
      : clean;
    if (!/^[0-9a-fA-F]{6}$/.test(full)) {
      return { r: 15, g: 157, b: 110 };
    }
    const num = parseInt(full, 16);
    return {
      r: (num >> 16) & 255,
      g: (num >> 8) & 255,
      b: num & 255
    };
  }

  function rgbToHex(r, g, b) {
    const clamp = (n) => Math.max(0, Math.min(255, Math.round(n)));
    return '#' + [r, g, b]
      .map((n) => clamp(n).toString(16).padStart(2, '0'))
      .join('');
  }

  function adjustBrightness(hex, amount) {
    const { r, g, b } = hexToRgb(hex);
    return rgbToHex(r + amount, g + amount, b + amount);
  }

  function getContrastText(hex) {
    const { r, g, b } = hexToRgb(hex);
    // Luminancia relativa aproximada (YIQ)
    const yiq = (r * 299 + g * 587 + b * 114) / 1000;
    return yiq >= 158 ? '#0f172a' : '#ffffff';
  }

  function rgba(hex, alpha) {
    const { r, g, b } = hexToRgb(hex);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  /**
   * Aplica la identidad visual de un complejo al documento (:root)
   * @param {Object} branding { primaryColor, secondaryColor, mode }
   */
  function applyTenantTheme(branding) {
    if (!branding) return;
    const root = document.documentElement;
    const primary = branding.primaryColor || '#0f9d6e';
    const secondary = branding.secondaryColor || '#0f172a';
    const mode = branding.mode === 'dark' ? 'dark' : 'light';

    root.setAttribute('data-theme', mode);
    root.style.setProperty('--brand-primary', primary);
    root.style.setProperty('--brand-primary-hover', adjustBrightness(primary, mode === 'dark' ? 16 : -22));
    root.style.setProperty('--brand-primary-soft', rgba(primary, mode === 'dark' ? 0.18 : 0.11));
    root.style.setProperty('--brand-primary-ring', rgba(primary, mode === 'dark' ? 0.36 : 0.26));
    root.style.setProperty('--on-brand', getContrastText(primary));

    root.style.setProperty('--brand-secondary', secondary);
    root.style.setProperty('--brand-secondary-soft', rgba(secondary, mode === 'dark' ? 0.22 : 0.08));
    root.style.setProperty('--on-secondary', getContrastText(secondary));

    if (branding.fontFamily) {
      root.style.setProperty('--font-sans', branding.fontFamily);
    }
  }

  /**
   * Aplica estilos de vista previa a un contenedor aislado (sin alterar toda la página)
   */
  function applyPreviewTheme(element, branding) {
    if (!element || !branding) return;
    const primary = branding.primaryColor || '#0f9d6e';
    const secondary = branding.secondaryColor || '#0f172a';
    const isDark = branding.mode === 'dark';

    element.style.setProperty('--preview-primary', primary);
    element.style.setProperty('--preview-secondary', secondary);
    element.style.setProperty('--preview-on-primary', getContrastText(primary));
    element.style.setProperty('--preview-bg', isDark ? '#090d16' : '#f4f6f8');
    element.style.setProperty('--preview-surface', isDark ? '#111827' : '#ffffff');
    element.style.setProperty('--preview-text', isDark ? '#f1f5f9' : '#0f172a');
  }

  /**
   * Alterna rápidamente claro/oscuro en el tema actual (útil para demo y admin)
   */
  function toggleThemeMode() {
    const current = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    return next;
  }

  const PALETTE_PRESETS = [
    { name: 'Cancha Esmeralda', primaryColor: '#0f9d6e', secondaryColor: '#0f2922', mode: 'light' },
    { name: 'Arena Eléctrica', primaryColor: '#06b6d4', secondaryColor: '#0f172a', mode: 'dark' },
    { name: 'Potrero Terracota', primaryColor: '#ea580c', secondaryColor: '#1e293b', mode: 'light' },
    { name: 'Azul Nocturno', primaryColor: '#3b82f6', secondaryColor: '#111827', mode: 'dark' },
    { name: 'Club Clásico', primaryColor: '#7c3aed', secondaryColor: '#1e1b4b', mode: 'light' }
  ];

  global.ThemeEngine = {
    applyTenantTheme,
    applyPreviewTheme,
    toggleThemeMode,
    getContrastText,
    adjustBrightness,
    PALETTE_PRESETS
  };
})(window);
