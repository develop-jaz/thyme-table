# Thyme Table

Thyme Table was born out of my AI/ML for Leaders course at Columbia University and an interest in exploring how artificial intelligence could solve the everyday problem of figuring out what to eat without going over budget.

Meal planning *sounds* simple until you're trying to balance grocery prices, nutritional goals, dietary preferences, ingredients you already have, and what is actually available near you.

I wanted to explore whether AI could make that process a little easier.

The result is Thyme Table, an AI-powered meal planning and grocery optimization platform that combines generative AI with mathematical optimization and real-world data.

## What It Does

- Generates personalized meal plans
- Builds shopping lists around a specified budget
- Accounts for dietary and nutritional preferences
- Discovers nearby grocery stores
- Researches grocery prices across retailers
- Optimizes ingredient quantities
- Incorporates pantry inventory into meal planning

## Under the Hood

One of the questions I wanted to explore was where AI is genuinely useful and where more traditional computational methods are better suited to the problem.

Rather than asking a language model to handle the entire planning process, Thyme Table separates natural language interpretation, data retrieval, mathematical optimization, and validation.

Gemini helps interpret preferences and generate recipe recommendations, while a mathematical optimization engine handles the more structured problem of balancing ingredient requirements and costs.

The system also incorporates external nutrition data, grocery price research, and store discovery to ground its recommendations beyond the language model itself.

## Technology Stack

| Component                 | Technology                            |
| ------------------------- | ------------------------------------- |
| Frontend                  | React, TypeScript, Vite, Tailwind CSS |
| Backend                   | Python, FastAPI                       |
| Generative AI             | Google Gemini                         |
| Mathematical Optimization | SciPy                                 |
| Nutrition Data            | USDA FoodData Central                 |
| Store Discovery           | OpenStreetMap                         |
| Early Prototyping         | Streamlit                             |

## An Early Experiment

During prototype development, I evaluated the optimization engine using 180 grocery offers across 15 foods and seven retailers.

The system generated a seven-day, 21-meal plan with a modeled grocery cost of $36.55 against a $60 budget.

These were prototype results rather than guaranteed real-world prices, but they provided an encouraging starting point for exploring the feasibility of budget-aware meal planning.

## Repository Structure

```
thyme-table/
├── backend/
│   ├── thyme_research/
│   ├── tests/
│   ├── api.py
│   ├── engine.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   └── package.json
└── START_HERE.md
```

The repository also contains earlier experiments and research implementations that document the evolution of the planning engine.

## Getting Started

```bash
git clone https://github.com/develop-jaz/thyme-table.git
cd thyme-table
```

Refer to `START_HERE.md` and the backend README for dependency installation, environment configuration, and startup instructions.

Environment variable templates are included. You will need to supply your own API credentials.

## Testing

The project includes automated tests covering the optimization engine, research pipeline, agent behavior, service integration, and frontend-backend data contracts.

## What I Learned

Building Thyme Table gave me an opportunity to go beyond simply integrating an AI API into an application.

I got to explore how AI, traditional algorithms, external data sources, and software architecture can work together to solve a more complex problem.

It also reinforced the importance of designing around the limitations of AI rather than assuming a language model is the best solution for every part of a system.

## What's Next?

Thyme Table is still an evolving prototype. Some areas I'd love to explore further include:

- More reliable and comprehensive grocery price data
- Expanded nutritional and dietary constraints
- Improved optimization performance
- Better handling of ingredient substitutions
- Production deployment and real-world user testing

---

Started as a graduate school project. Built out of curiosity about what AI can actually do for everyday life. Still evolving!
