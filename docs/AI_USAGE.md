### Which AI tools we used, and for which phase.
ChatGPT was used at every stage. We wrote ourselves the definitions of the basic inputs, keywords, punctuation, etc in the lexer, as well as the grammar that the LL(1) parser reads.

### One example where the AI was helpful.
AI was very helpful for main.py which matched the execution commands given by the professor.

### One example where the AI was wrong, and what we did about it
The AI generated AST starting from parser stage, which was not the direction we wanted. We separated AST and put it into the IR stage.

### How we tested your compiler (what we wrote by hand, what we generated).
After setting up the example input, we tested the compiler using the command ./run.sh in 'bash' terminal of VS Code.

### Two files we can explain line by line.
minibook_lexer.py & minibook_ir.py