/**
 * Feature Flags Configuration
 * 
 * Controls which UI features are visible to users.
 * Can be toggled via environment variables.
 */

export const FEATURES = {
  /**
   * Show AI thinking blocks in chat bubbles
   * Shows the AI's internal reasoning process
   */
  showThinkingBlocks: import.meta.env.VITE_SHOW_THINKING_BLOCKS !== 'false',
  
  /**
   * Show todo/task list in sidebar
   */
  showTodos: import.meta.env.VITE_SHOW_TODOS !== 'false',
  
  /**
   * Show file operation badges in chat
   */
  showFileOperations: import.meta.env.VITE_SHOW_FILE_OPERATIONS !== 'false',
  
  /**
   * Show tool call timeline
   */
  showToolCalls: import.meta.env.VITE_SHOW_TOOL_CALLS !== 'false',
} as const;
