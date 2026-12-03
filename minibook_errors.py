class MiniBookError(ValueError):
    """A diagnostic with a 1-based position and a stable error code."""

    def __init__(self, filename: str, line: int, column: int, code: str, message: str):
        self.line = line
        self.column = column
        self.code = code

        name = str(filename)
        
        if not name.isprintable():
            name = repr(name)[1:-1]
            
        super().__init__(f"{name}:{line}:{column}: error[{code}]: {message}")
