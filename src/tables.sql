CREATE TABLE reports (
	safety_report_id	VARCHAR(50) PRIMARY KEY,
	receive_date		DATE,
	patient_age_yrs		DOUBLE PRECISION CHECK(patient_age_yrs >=0 and patient_age_yrs <=120),
	patient_sex			TEXT CHECK(patient_sex IN ('Male','Female','Unknown')),
	is_serious			Boolean not Null
);

CREATE TABLE report_drugs (
	safety_report_id 	VARCHAR(50) references reports(safety_report_id),
	standard_generic	text not Null,
	reported_drug_name	text,
	PRIMARY KEY (safety_report_id, standard_generic)
);

CREATE TABLE report_reactions (
	safety_report_id 	VARCHAR(50) references reports(safety_report_id),
	adverse_event_pt	text NOT NULL,
	PRIMARY KEY (safety_report_id, adverse_event_pt)
);