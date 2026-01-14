export const ADMIN_BASE_SEGMENT = "console" as const;
export const ADMIN_BASE_PATH = `/${ADMIN_BASE_SEGMENT}` as const;

export function adminPath(path: string = ""): string {
  const normalized = path.replace(/^\/+/, "");
  return normalized ? `${ADMIN_BASE_PATH}/${normalized}` : ADMIN_BASE_PATH;
}

export function isAdminPathname(pathname: string): boolean {
  return (
    pathname === ADMIN_BASE_PATH || pathname.startsWith(`${ADMIN_BASE_PATH}/`)
  );
}
