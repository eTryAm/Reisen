import { create } from "zustand";
import { persist } from "zustand/middleware";
import { User, UserType } from "@/types";
import { AuthTokens } from "@/types/auth";
import { apiClient } from "@/lib/api-client";

interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  userType: UserType | null;
  isLoading: boolean;

  setTokens: (tokens: AuthTokens) => void;
  setUser: (user: User) => void;
  logout: () => void;
  checkAuth: () => boolean;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      isAuthenticated: false,
      userType: null,
      isLoading: false,

      setTokens: (tokens: AuthTokens) => {
        apiClient.setTokens(tokens);
        set({
          user: null,
          isAuthenticated: true,
          userType: tokens.user_type,
        });
      },

      setUser: (user: User) => set({ user }),

      logout: () => {
        apiClient.clearTokens();
        set({ user: null, isAuthenticated: false, userType: null });
      },

      checkAuth: () => {
        const accessToken = apiClient.getAccessToken();
        const refreshToken = apiClient.getRefreshToken();
        return Boolean(accessToken || refreshToken);
      },
    }),
    {
      name: "reisen-auth",
      partialize: (state) => ({
        userType: state.userType,
        isAuthenticated: state.isAuthenticated,
        user: state.user,
      }),
    }
  )
);
