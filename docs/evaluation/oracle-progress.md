# Pre-engine oracle progress (not frozen)

ADR-005 applies. Reference source coverage checks compare canonical fixture payload and explicit expected IDs, independently of production code. The new 28-snapshot expectation set contains explicit expected arithmetic, file-level coverage consistency and intentionally invalid inputs. It does not establish runtime classification, coverage publication, date-scope completeness, authorization or replay. F09's operation recipe omits events and bank, unlike the raw file collection; F06 contains dangling evidence for EV-4; preserve both distinctions. F05/H04/H08/H10 initial snapshots are not execution of their multi-stage contracts.

Prior CI: 17 passed. New candidate adds 28 snapshot checks, 8 staged byte checks (13 stages) and inventory assertion. Full T03 freeze still requires explicit runtime operation outcomes, pilot and held-out cases, authority/precedence checks and a versioned manifest. No production financial code.
