import { useState, useRef, useEffect } from "react";
import { Link, useNavigate } from "react-router";
import clsx from "clsx";
import { ChevronDown, Settings, CreditCard, LogOut } from "lucide-react";
import { authClient } from "~/utils/auth-client";

interface UserProfileDropdownProps {
  user: {
    name?: string | null;
    email?: string | null;
    image?: string | null;
  };
}

export function UserProfileDropdown({
  user,
}: UserProfileDropdownProps) {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  const generatedAvatar = `https://api.dicebear.com/9.x/lorelei/svg?seed=${user.name || "User"}`;
  const avatarSrc = generatedAvatar;

  const handleLogout = async () => {
    setIsOpen(false);
    await authClient.signOut({
      fetchOptions: {
        onSuccess: () => {
          navigate("/login");
        },
      },
    });
  };

  return (
    <div className="relative h-full" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="flex h-full cursor-pointer items-center gap-2 border-x border-transparent px-4 transition-all hover:bg-neutral-800"
      >
        <div className="flex h-8 w-8 items-center justify-center rounded-full border border-neutral-700 bg-neutral-800">
          <img
            src={avatarSrc}
            alt={user.name || "User"}
            className="h-full w-full object-cover"
          />
        </div>
        <span className="hidden text-sm font-medium text-neutral-200 uppercase sm:block">
          {user.name || "User"}
        </span>
        <ChevronDown
          className={clsx(
            "h-4 w-4 text-neutral-500 transition-transform",
            isOpen && "rotate-180"
          )}
        />
      </button>

      {isOpen && (
        <div className="ring-opacity-5 absolute top-full right-0 z-50 w-64 border border-neutral-700 bg-black shadow-lg ring-1 ring-black focus:outline-none">
          <div className="flex items-center gap-3 border-b border-neutral-700 px-4 py-3">
            <div className="h-10 w-10 rounded-full border border-neutral-700 bg-neutral-800">
              <img
                src={avatarSrc}
                alt={user.name || "User"}
                className="h-full w-full object-cover"
              />
            </div>
            <div className="overflow-hidden">
              <p className="truncate text-sm font-medium text-white uppercase">
                {user.name || "User"}
              </p>
              <p className="truncate text-xs text-neutral-400">{user.email}</p>
            </div>
          </div>
          <div className="flex flex-col">
            <Link
              to="/billing"
              className="flex cursor-pointer items-center gap-2 border-b border-neutral-700 px-4 py-2 text-sm text-neutral-300 hover:bg-neutral-800"
              onClick={() => setIsOpen(false)}
            >
              <CreditCard className="h-4 w-4" />
              Billing
            </Link>
            <Link
              to="/settings"
              className="flex cursor-pointer items-center gap-2 border-b border-neutral-700 px-4 py-2 text-sm text-neutral-300 hover:bg-neutral-800"
              onClick={() => setIsOpen(false)}
            >
              <Settings className="h-4 w-4" />
              Settings
            </Link>
          </div>

          <button
            onClick={handleLogout}
            className="flex w-full cursor-pointer items-center gap-2 px-4 py-2 text-sm text-red-400 hover:bg-red-900/20"
          >
            <LogOut className="h-4 w-4" />
            Log out
          </button>
        </div>
      )}
    </div>
  );
}
