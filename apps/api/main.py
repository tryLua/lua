"""
Lua AI Builder - Main Entry Point
Supports both CLI and API server modes
"""
import sys
import argparse

def main():
    parser = argparse.ArgumentParser(
        description="Lua AI Builder - CLI and API Server",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run in CLI mode with a prompt
  python main.py "Create a landing page"
  
  # Start API server
  python main.py --serve
  
  # Start API server on custom port
  python main.py --serve --port 8080
        """
    )
    
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Start the API server instead of running CLI"
    )
    
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for API server (default: 8000)"
    )
    
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host for API server (default: 0.0.0.0)"
    )
    
    parser.add_argument(
        "prompt",
        nargs="?",
        help="The prompt for the AI agent (CLI mode only)"
    )
    
    args = parser.parse_args()
    
    # Route to server or CLI
    if args.serve:
        from src.server import start_server
        start_server(host=args.host, port=args.port)
    else:
        # CLI mode
        if not args.prompt:
            parser.print_help()
            print("\n❌ Error: Please provide a prompt or use --serve to start the API server")
            sys.exit(1)
        
        from src.cli import run_cli
        run_cli(args.prompt)

if __name__ == "__main__":
    main()
