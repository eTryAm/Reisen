import { create } from "zustand";
import { persist } from "zustand/middleware";

interface AdminScopeState {
  selectedCityId: string; // "" means "All Cities"
  setSelectedCityId: (cityId: string) => void;
}

export const useAdminScopeStore = create<AdminScopeState>()(
  persist(
    (set) => ({
      selectedCityId: "",
      setSelectedCityId: (cityId: string) => set({ selectedCityId: cityId }),
    }),
    {
      name: "reisen-admin-scope",
    }
  )
);
