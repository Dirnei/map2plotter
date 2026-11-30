## MODIFIED Requirements

### Requirement: Container hosts the web interface
The Docker image SHALL start the web interface on port 8000, listening on all container interfaces, when it is run without arguments. When the first argument starts with `-`, the image SHALL run the poster CLI with those arguments instead. The project SHALL provide a Docker Compose file that runs the web interface. That file SHALL publish the port on the host's loopback interface by default, and SHALL persist generated posters, the map data cache and ICC profiles in the project's `posters/`, `cache/` and `profiles/` directories.

#### Scenario: Container defaults to web UI
- **WHEN** the user runs `docker run -p 127.0.0.1:8000:8000 <image>` without arguments
- **THEN** the web interface is reachable at `http://localhost:8000/`

#### Scenario: CLI still available in container
- **WHEN** the user runs `docker run <image> --city Paris --country France`
- **THEN** the poster CLI runs with those arguments, as it did before

#### Scenario: Compose
- **WHEN** the user runs `docker compose up -d` in the project directory
- **THEN** the web interface is served on `127.0.0.1:8000`, and posters generated through it appear in the host's `posters/` directory

#### Scenario: Profiles persisted
- **WHEN** the user uploads an ICC profile through the web interface running with Compose
- **THEN** the file appears in the host's `profiles/` directory and is still listed after the container is recreated
