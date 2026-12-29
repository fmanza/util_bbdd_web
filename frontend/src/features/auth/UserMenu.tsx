import { Badge, Button, Menu, Text, VisuallyHidden } from '@mantine/core';
import { IconCheck, IconDeviceDesktop, IconLanguage, IconMoon, IconSun } from '@tabler/icons-react';
import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { LANGUAGES } from '../../i18n';
import { can, type ColorScheme, useLogout, useMe, useUpdateLanguage, useUpdatePreferences } from './useAuth';

const THEME_OPTIONS: readonly { value: ColorScheme; icon: typeof IconSun }[] = [
  { value: 'light', icon: IconSun },
  { value: 'dark', icon: IconMoon },
  { value: 'auto', icon: IconDeviceDesktop },
];

/** `Menu.Item` fija `role="menuitem"` (Mantine 9) y no deja cambiarlo por props; React no vuelve a escribir un
 *  atributo cuya prop no cambia, así que basta con fijarlo al montar. `auth.test.tsx` vigila el rol. */
function asMenuItemRadio(node: HTMLElement | null) {
  node?.setAttribute('role', 'menuitemradio');
}

export function UserMenu() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const logout = useLogout();
  const preferences = useUpdatePreferences();
  const language = useUpdateLanguage();
  const themeLabelId = useId();
  const themeErrorId = useId();
  const languageLabelId = useId();
  const languageErrorId = useId();

  if (!me) {
    return null;
  }

  // El rol de «usuario» no se enseña: es el normal.
  const role =
    me.role.builtin === 'user' ? null : me.role.builtin ? t(`roles.${me.role.builtin}`) : me.role.name;

  const onLogout = () => {
    if (logout.isPending) return;
    logout.mutate(undefined, { onSuccess: () => void navigate('/login', { replace: true }) });
  };

  return (
    <>
      <Menu
        position="bottom-end"
        withinPortal
        // Al cerrar se limpia el aviso de error, pero nunca con un guardado en curso: `reset()` desengancha la mutación
        // y volvería a activar las opciones mientras la petición sigue viva (carrera de dos guardados).
        onClose={() => {
          if (!preferences.isPending) preferences.reset();
          if (!language.isPending) language.reset();
          if (!logout.isPending) logout.reset();
        }}
      >
        <Menu.Target>
          <Button
            variant="subtle"
            rightSection={
              role === null ? undefined : (
                <Badge size="xs" variant="light" tt="none">
                  {role}
                </Badge>
              )
            }
            aria-label={t('auth.userMenu', {
              name: role === null ? me.display_name : `${me.display_name}, ${role}`,
            })}
          >
            {/* El espacio separa el nombre del rol en el texto del botón (WCAG 2.5.3). */}
            {`${me.display_name} `}
          </Button>
        </Menu.Target>
        <Menu.Dropdown>
          <Menu.Label>{me.username}</Menu.Label>
          <Menu.Item component={Link} to="/account/storage">
            {t('auth.myStorage')}
          </Menu.Item>
          {can(me, 'tokens.use') && (
            <Menu.Item component={Link} to="/account/tokens">
              {t('nav.tokens')}
            </Menu.Item>
          )}
          <Menu.Item component={Link} to="/account/password">
            {t('auth.changePassword')}
          </Menu.Item>
          <Menu.Item component={Link} to="/help">
            {t('help.centerTitle')}
          </Menu.Item>
          <Menu.Divider />
          <Menu.Label id={themeLabelId}>{t('theme.label')}</Menu.Label>
          <div
            role="group"
            aria-labelledby={themeLabelId}
            aria-describedby={preferences.isError ? themeErrorId : undefined}
          >
            {THEME_OPTIONS.map(({ value, icon: Icon }) => {
              const checked = me.color_scheme === value;
              const busy = preferences.isPending;
              return (
                <Menu.Item
                  key={value}
                  ref={asMenuItemRadio}
                  aria-checked={checked}
                  closeMenuOnClick={false}
                  // Mientras se guarda: `aria-disabled` (no `disabled`), para que la opción con el foco lo conserve y el
                  // teclado siga dentro del menú (WCAG 2.4.3); el clic se ignora abajo.
                  aria-disabled={busy}
                  data-disabled={busy}
                  leftSection={<Icon size={16} stroke={1.6} aria-hidden />}
                  rightSection={checked ? <IconCheck size={16} stroke={1.8} aria-hidden /> : undefined}
                  // Sin guarda `checked`: en otra pestaña la marca (de `me`, en caché) puede no coincidir con el tema
                  // aplicado (sincronizado por `storage`); el PATCH es idempotente.
                  onClick={() => {
                    if (!busy) preferences.mutate(value);
                  }}
                >
                  {t(`theme.${value}`)}
                </Menu.Item>
              );
            })}
          </div>
          {/* Aviso visible sin rol (un `menu` solo admite opciones, grupos y separadores): describe el grupo y se
            anuncia desde la región `alert` de fuera del menú. */}
          {preferences.isError && (
            <Text id={themeErrorId} size="sm" c="red" px="sm" py={4} maw={240}>
              {t('theme.saveFailed')}
            </Text>
          )}
          <Menu.Divider />
          <Menu.Label id={languageLabelId}>{t('language.label')}</Menu.Label>
          <div
            role="group"
            aria-labelledby={languageLabelId}
            aria-describedby={language.isError ? languageErrorId : undefined}
          >
            {LANGUAGES.map((value) => {
              const checked = me.language === value;
              const busy = language.isPending;
              return (
                <Menu.Item
                  key={value}
                  ref={asMenuItemRadio}
                  lang={value}
                  aria-checked={checked}
                  closeMenuOnClick={false}
                  aria-disabled={busy}
                  data-disabled={busy}
                  leftSection={<IconLanguage size={16} stroke={1.6} aria-hidden />}
                  rightSection={checked ? <IconCheck size={16} stroke={1.8} aria-hidden /> : undefined}
                  onClick={() => {
                    if (!busy && !checked) language.mutate(value);
                  }}
                >
                  {/* Cada idioma con su propio nombre (Español, English), como en doc_organize_web. */}
                  {t(`language.${value}`)}
                </Menu.Item>
              );
            })}
          </div>
          {language.isError && (
            <Text id={languageErrorId} size="sm" c="red" px="sm" py={4} maw={240}>
              {t('language.saveFailed')}
            </Text>
          )}
          <Menu.Divider />
          {/* El menú sigue abierto hasta que el servidor responde: si falla, el aviso se ve aquí mismo. */}
          <Menu.Item
            onClick={onLogout}
            closeMenuOnClick={false}
            aria-disabled={logout.isPending}
            data-disabled={logout.isPending}
          >
            {t('auth.logout')}
          </Menu.Item>
          {logout.isError && (
            <Text size="sm" c="red" px="sm" py={4} maw={240}>
              {t('auth.logoutFailed')}
            </Text>
          )}
        </Menu.Dropdown>
      </Menu>
      {preferences.isError && <VisuallyHidden role="alert">{t('theme.saveFailed')}</VisuallyHidden>}
      {language.isError && <VisuallyHidden role="alert">{t('language.saveFailed')}</VisuallyHidden>}
      {logout.isError && <VisuallyHidden role="alert">{t('auth.logoutFailed')}</VisuallyHidden>}
    </>
  );
}
