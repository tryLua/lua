import { create } from "zustand";

interface PromptState {
  prompt: string;
  image: File | null;
  setPrompt: (prompt: string) => void;
  setImage: (image: File | null) => void;
}

export const usePromptStore = create<PromptState>((set) => ({
  prompt: "",
  image: null,
  setPrompt: (prompt) => set({ prompt }),
  setImage: (image) => set({ image }),
}));
