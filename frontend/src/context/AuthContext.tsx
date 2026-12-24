import React, { createContext, useContext, useEffect, useState } from "react";
import { api, getToken, setToken } from "../lib/api";
import type { Shop, SystemStatus, User } from "../types";

interface AuthCtx {
  user: User | null;
  shop: Shop | null;
  system: SystemStatus | null;
  loading: boolean;
  setSession: (token: string, user: User, shop: Shop) => void;
  refreshShop: (shop: Shop) => void;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [shop, setShop] = useState<Shop | null>(null);
  const [system, setSystem] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.systemStatus().then(setSystem).catch(() => {});
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .me()
      .then((d) => {
        setUser(d.user);
        setShop(d.shop);
      })
      .catch(() => {
        setToken(null);
        setUser(null);
        setShop(null);
      })
      .finally(() => setLoading(false));

    const onUnauth = () => {
      setUser(null);
      setShop(null);
    };
    window.addEventListener("dukaanos:unauthorized", onUnauth);
    return () => window.removeEventListener("dukaanos:unauthorized", onUnauth);
  }, []);

  const setSession = (token: string, u: User, s: Shop) => {
    setToken(token);
    setUser(u);
    setShop(s);
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    setToken(null);
    setUser(null);
    setShop(null);
  };

  return (
    <Ctx.Provider value={{ user, shop, system, loading, setSession, refreshShop: setShop, logout }}>
      {children}
    </Ctx.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be inside AuthProvider");
  return ctx;
}
