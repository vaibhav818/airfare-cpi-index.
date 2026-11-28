# IndiAFI: Real-Time Airfare Price Index for India (CPI Augmentation)

[![Django](https://img.shields.io/badge/Django-6.1-092E20?style=flat&logo=django&logoColor=white)](https://www.djangoproject.com/)
[![MongoDB](https://img.shields.io/badge/MongoDB-8.2-47A248?style=flat&logo=mongodb&logoColor=white)](https://www.mongodb.com/)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)

> **Academic Project:** Continuous Assessment 3 (CA3)  
> **Course Code:** INT253  
> **Course Name:** Web Development in Python using Django  
> **Theme:** Smart Automation  
> **Topic:** Development of a Real-time Airfare Price Index for India through Automated Web Scraping of Airline and Online Travel Aggregator Portals for Augmentation of the Consumer Price Index (CPI)

---

## 👥 Team Members
1. **Vaibhav Kumar** (Reg. No: 12308868)
2. **Shivam Tiwari** (Reg. No: 12308284)
3. **Ayush Kamboj** (Reg. No: 12307626)
4. **Anurag Sharma** (Reg. No: 12307669)

---

## 📌 Project Overview
The official Consumer Price Index (CPI) released monthly by the Ministry of Statistics and Programme Implementation (MoSPI) has an inherent reporting lag of 30 to 45 days. In the civil aviation sector, airlines utilize dynamic yield management algorithms where ticket prices fluctuate continuously based on advance booking windows, departure hours, and seasonal travel surges.

**IndiAFI** is an automated data pipeline and web application that extracts flight ticket prices across major Indian domestic carriers (IndiGo, Air India, SpiceJet, Akasa Air) and travel aggregators (MakeMyTrip, EaseMyTrip, Yatra). The system stores observations in MongoDB, computes elementary and aggregate price indices, and provides a real-time inflation nowcast for the transport group.

---

## 🏗️ System Architecture
```
+-----------------------------------------------------------------+
|                    ONLINE FLIGHT PORTALS                        |
|   [MakeMyTrip]   [EaseMyTrip]   [Yatra]   [IndiGo]   [Air India]|
+--------------------------------+--------------------------------+
                                 |
                                 v
+--------------------------------+--------------------------------+
|                   AUTOMATED SCRAPING ENGINE                     |
|  - Multi-horizon extraction (1, 3, 7, 15, 30 days prior)        |
|  - Rate-limit & User-Agent rotation                             |
|  - 10 DGCA Domestic Corridors (DEL-BOM, BLR-DEL, BOM-MAA, etc.)|
+--------------------------------+--------------------------------+
                                 |
                                 v
+--------------------------------+--------------------------------+
|                 MONGODB 8.2 DATABASE CLUSTER                    |
|  - routes (DGCA Basket & Base Fare P0)                          |
|  - scraped_fares (Observations with compound indexes)           |
|  - airfare_indices (Time series of index values)                |
|  - cpi_benchmarks (Official MoSPI benchmarks)                   |
|  - scraper_jobs (Audit logs)                                    |
+--------------------------------+--------------------------------+
                                 |
                                 v
+--------------------------------+--------------------------------+
|              PRICE INDEX COMPUTATION ENGINE                     |
|  - Elementary Jevons Geometric Mean                             |
|  - Ratio of Averages (Dutot) & Carli Index                      |
|  - Laspeyres-type DGCA Traffic Weighted Aggregate               |
|  - Transport CPI Augmentation & Nowcast Synthesis               |
+--------------------------------+--------------------------------+
                                 |
                                 v
+--------------------------------+--------------------------------+
|                   DJANGO 6.1 WEB APPLICATION                   |
|  - Executive Fintech Dashboard                                  |
|  - MongoDB Raw Observations Explorer (Filters & Search)         |
|  - Interactive What-If Sensitivity Simulator                    |
|  - REST APIs & CSV Export                                       |
+-----------------------------------------------------------------+
```

---

## 📊 Econometric & Mathematical Formulations

### 1. Elementary Jevons Index ($I_J$)
For unweighted price relatives within a route across $n$ flight observations:
$$I_J = \left(\prod_{k=1}^n \frac{p_{kt}}{p_{k0}}\right)^{1/n} \times 100 = \exp\left(\frac{1}{n}\sum_{k=1}^n \ln\left(\frac{p_{kt}}{p_{k0}}\right)\right) \times 100$$
*Satisfies Time Reversal ($I_{0,t} \cdot I_{t,0} = 1$) and Transitivity axioms as specified by the IMF/ILO Consumer Price Index Manual.*

### 2. Laspeyres Nationwide Airfare Index ($I_{AFI}$)
Aggregating across domestic routes using official Directorate General of Civil Aviation (DGCA) passenger traffic weights $w_i$:
$$I_{AFI}(t) = \frac{\sum_{i=1}^M w_i \cdot I_i(t)}{\sum_{i=1}^M w_i}$$

### 3. CPI Augmentation & Nowcasting
Integrating real-time airfare index into the official MoSPI Transport sub-index:
$$CPI_{Augmented}(t) = (1 - \gamma) \cdot CPI_{Official}(t_{prev}) + \gamma \cdot \left(\frac{I_{AFI}(t)}{100} \times \text{Base Parity}\right)$$
where $\gamma = 0.12$ represents the civil aviation expenditure weight in the urban transport basket.

---

## 🚀 Installation & Setup

### Prerequisites
- Python 3.12 or 3.13
- MongoDB 8.2 (Local or MongoDB Atlas cluster)

### 1. Clone the Repository
```bash
git clone https://github.com/vaibhav818/airfare-cpi-index..git
cd airfare-cpi-index.
```

### 2. Install Dependencies
```bash
pip install django pymongo dnspython requests beautifulsoup4
```

### 3. Configure Database Connection
By default, the application connects to local MongoDB on port `27017`.  
To use MongoDB Atlas, create a `.env` file in the project root:
```ini
MONGODB_URI=mongodb+srv://<username>:<password>@your-cluster.mongodb.net/?retryWrites=true&w=majority
MONGODB_NAME=airfare_cpi_db
```

### 4. Seed Data & Precompute Indices
```bash
python manage.py seed_data
```
This initializes the DGCA route basket, seeds MoSPI benchmarks, runs an initial scraping batch, and computes historical price indices.

### 5. Start the Development Server
```bash
python manage.py runserver 127.0.0.1:8000
```
Open your browser at `http://127.0.0.1:8000/`.

---

## 🧪 Running Tests
The project includes unit and integration tests covering views, API endpoints, economic formulas, and database queries:
```bash
python manage.py test
```

---

## 📂 Project Structure
```
├── airfare_index_project/      # Django configuration & settings
│   ├── settings.py             # Settings & database configuration
│   ├── urls.py                 # URL routing
│   └── wsgi.py
├── airfare_core/               # Core application logic
│   ├── db.py                   # MongoDB connection & index initialization
│   ├── models.py               # Data models & PyMongo aggregation DAO
│   ├── scraper.py              # Automated multi-portal scraping engine
│   ├── index_calculator.py     # Jevons, Dutot, Laspeyres & CPI augment engine
│   ├── views.py                # View controllers & JSON API endpoints
│   ├── urls.py                 # App routing
│   ├── tests.py                # Unit test suite
│   └── management/commands/
│       └── seed_data.py        # Management command for seeding
├── templates/                  # Frontend templates
│   ├── base.html               # Main layout & sidebar
│   ├── dashboard.html          # Overview & Chart.js visualizations
│   ├── fares_table.html        # Filterable flight database explorer
│   └── simulator.html          # Interactive sensitivity simulator
├── static/
│   └── css/styles.css          # Fintech dashboard styling
├── test_atlas_connection.py    # Diagnostic script for MongoDB Atlas
├── manage.py
└── README.md
```

---

## 📜 License
This project is developed for academic evaluation under course INT253.
