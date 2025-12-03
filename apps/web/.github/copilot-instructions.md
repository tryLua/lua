# Copilot Instruction

## Tools and Conventions

1. **Tailwind CSS**: Used for styling the application.
2. **Context7**: Utilized in agent mode for accessing and managing documentation.
3. **Bun**: Employed as the environment and package manager.
4. **Train-case Naming Convention**: All file names follow the train-case pattern (e.g., `file-name.tsx`).
5. **Type-Checking Only**: Avoid running build commands; use type-checking to validate the code.
   - Run `typecheck` after significant changes or before commits. Do not run `tsc` or `react-router typegen` after every minor edit to keep iteration fast.
6. **Prettier**: Use Prettier to format the codebase consistently.
   - Only run Prettier on a file (or the repo) when changes are significant, when preparing commits, or when requested. Avoid running formatters after every small edit during iterative changes.
7. **Avoid Running Dev Server**: Do not run the development server; rely on other tools for validation and testing.
8. **UI Styling Based on Prompts**: Style UI elements only as explicitly specified in the user’s prompts, using Tailwind CSS or other predefined methods.
9. **Zustand**: Used for shared state management, following its style of code. Never use React Context API.

10. **Clickable elements**: All interactive elements (buttons, interactive anchors) should include the `cursor-pointer` Tailwind utility to ensure the pointer indicates interactivity.

## Notes

- Ensure all new files adhere to the train-case naming convention.
- Use `bun` for all package management tasks to maintain consistency.
- Refer to Context7 for documentation needs in agent mode.
- Run type-checking commands to validate code instead of building.
- Format code regularly using Prettier.
- Avoid running the development server during the workflow.
- Style UI elements only as explicitly directed in user prompts.
