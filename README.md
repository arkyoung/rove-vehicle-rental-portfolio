# Rove - Vehicle Rental Marketplace

Rove is a web-based vehicle rental marketplace developed as a Computer Science project. It provides a platform where vehicle owners can list vehicles for rent and users can browse available listings and make booking requests.

The project explores how a centralized digital platform can make vehicle discovery and rental booking more accessible.

## Features

- User registration and login.
- Separate dashboards for vehicle owners and renters.
- Vehicle listing creation and management.
- Browsing available vehicles.
- Rental booking requests and booking status tracking.
- Administrative dashboard for managing users and platform activity.
- Basic user verification functionality.
- Booking conflict checks to help prevent overlapping reservations.

## Technologies Used

- **Backend:** Python, Flask
- **Frontend:** HTML, CSS, Jinja2
- **Database:** SQLite
- **Deployment:** Render
- **Version Control:** Git and GitHub

## Project Structure

```text
rove-vehicle-rental-portfolio/
│
├── app.py
├── requirements.txt
├── .gitignore
│
├── static/
│   └── images/
│       └── ...
│
└── templates/
    ├── admin.html
    ├── login.html
    ├── register.html
    └── ...
```

## Running the Project Locally

1. Clone the repository:

   ```bash
   git clone YOUR_REPOSITORY_URL
   ```

2. Navigate into the project directory:

   ```bash
   cd rove-vehicle-rental-portfolio
   ```

3. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   ```

   On Windows PowerShell:

   ```powershell
   .venv\Scripts\Activate.ps1
   ```

4. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

5. Set the Flask secret key. Generate a key with:

   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Then set it in PowerShell, replacing the placeholder with the generated value:

   ```powershell
   $env:SECRET_KEY="your-generated-secret-key"
   ```

6. Start the application:

   ```bash
   python app.py
   ```

7. Open the local address displayed in your terminal in a web browser.

## Project Limitations

Rove was developed as a functional prototype. Some features are simplified or simulated:

- User verification uses a basic verification workflow and does not connect to an external identity verification provider.
- The application does not process real online payments.
- It does not use physical GPS or IoT tracking devices.
- SQLite is used for database storage. The current deployment setup does not provide persistent storage for the database and uploaded files across certain Render restarts or redeployments.

These limitations provide opportunities for future development.

## Future Improvements

- Integration with a secure online payment gateway.
- Persistent cloud database and file storage.
- Integration with external identity verification services.
- Improved security protections, including CSRF protection and stronger file-upload validation.
- Real-time vehicle location and tracking integration.

## Screenshots

### Homepage
![Rove Homepage](screenshots/homepage.png)

### Vehicle Listings
![Vehicle Listings](screenshots/vehicles.png)

### Booking Page
![Booking Page](screenshots/booking.png)

### Login Page
![Login Page](screenshots/login.png)

### Rentee Dashboard
![Rentee Dashboard](screenshots/rentee-dashboard.png)

### Renter Dashboard
![Renter Dashboard](screenshots/renter-dashboard.png)

## Project Status

Completed academic prototype. Further development and security improvements would be required before production use.