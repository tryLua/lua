import React from "react";
import clsx from "clsx";
import { motion } from "framer-motion";

type Props = {
  isPreview: boolean;
  setIsPreview: (v: boolean) => void;
};

const toggleVariants = {
  editor: { x: 0 },
  preview: { x: "100%" },
};

const buttonVariants = {
  active: { color: "#000000", fontWeight: 600 },
  inactive: { color: "#ffffff70" },
};

export default function EditorPreviewToggle({
  isPreview,
  setIsPreview,
}: Props) {
  return (
    <div className="relative inline-flex overflow-hidden rounded-full bg-neutral-800/10 p-1 font-medium">
      <motion.div
        className="absolute top-1 left-1 h-[calc(100%-0.5rem)] w-[calc(50%-0.25rem)] rounded-full bg-white"
        variants={toggleVariants}
        animate={isPreview ? "preview" : "editor"}
        transition={{ type: "spring", stiffness: 300, damping: 30 }}
      />
      <button
        type="button"
        className="relative z-10 flex w-20 cursor-pointer items-center justify-center rounded-full py-1 text-xs"
        onClick={() => setIsPreview(false)}
      >
        <motion.span
          variants={buttonVariants}
          animate={isPreview ? "inactive" : "active"}
          transition={{ duration: 0.2 }}
        >
          Editor
        </motion.span>
      </button>
      <button
        type="button"
        className="relative z-10 flex w-20 cursor-pointer items-center justify-center rounded-full py-1 text-xs"
        onClick={() => setIsPreview(true)}
      >
        <motion.span
          variants={buttonVariants}
          animate={isPreview ? "active" : "inactive"}
          transition={{ duration: 0.2 }}
        >
          Preview
        </motion.span>
      </button>
    </div>
  );
}
