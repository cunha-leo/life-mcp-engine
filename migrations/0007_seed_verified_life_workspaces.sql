BEGIN;
INSERT INTO life.workspace_registry (workspace_key,logical_key,canonical_drive_folder_id,canonical_path,workspace_kind,parent_workspace_key,policy_version)
VALUES
('knowledge.exploration.automation','knowledge.exploration.automation','1ApCyII7gANBYjCLtvLYhACV8CAa3xx-_','LIFE/03-Knowledge/Exploration/Automation','exploration',NULL,'REGISTRY-2.1.6'),
('knowledge.exploration.systems','knowledge.exploration.systems','1BJ6CPsMdLJqGcpEtjqEBbV0rTlPxgRPX','LIFE/03-Knowledge/Exploration/Systems','exploration',NULL,'REGISTRY-2.1.6'),
('knowledge.exploration.mkd','knowledge.exploration.mkd','1vIXq5CvL1Avfsbk7E_wzLhg-ERymioVA','LIFE/03-Knowledge/Exploration/MKD','exploration',NULL,'REGISTRY-2.1.6'),
('knowledge.courses','knowledge.courses','1T31AdDoxOfWfk43rPJSmUroKZqf8mgqs','LIFE/03-Knowledge/Courses','courses',NULL,'REGISTRY-2.1.6'),
('knowledge.formal_education','knowledge.formal_education','1v1sfEqFofVGMrAMipsO1kD42pnHu1z6Q','LIFE/03-Knowledge/Formal-Education','formal_education',NULL,'REGISTRY-2.1.6'),
('personal.projects','personal.projects','1hubrPB1dz9sNEaqczwN6NhmTF0JuS-HR','LIFE/01-Personal/Personal-Projects','personal_projects',NULL,'REGISTRY-2.1.6'),
('ventures.upexflow.projects','ventures.upexflow.projects','1LcF-IuGcBaFvw8QTvM15TuIz5VtI681j','LIFE/04-Ventures/UpexFlow/Projects','ventures_projects',NULL,'REGISTRY-2.1.6'),
('ventures.upexflow.products','ventures.upexflow.products','1XYEtMXOEwHt9C891T7rzEunYawUeKGwD','LIFE/04-Ventures/UpexFlow/Products','ventures_products',NULL,'REGISTRY-2.1.6'),
('knowledge.exploration.automation.mda','knowledge.exploration.automation.mda','1C_p8ODR01f54Sh_3CByciWXPK9ylRZIi','LIFE/03-Knowledge/Exploration/Automation/01-MDA-Luciana Papini','course','knowledge.exploration.automation','REGISTRY-2.1.6'),
('knowledge.exploration.automation.automatiklabs','knowledge.exploration.automation.automatiklabs','1MoBu2f5jpVbbh2ZDtFXBHRQrkY3e4Fa1','LIFE/03-Knowledge/Exploration/Automation/02-AutomatikLabs-Rafael Melgaço','course','knowledge.exploration.automation','REGISTRY-2.1.6'),
('knowledge.exploration.automation.pixel','knowledge.exploration.automation.pixel','1HiaZCBvzmvCf4T8hFoJLGVxO77Dc_0xI','LIFE/03-Knowledge/Exploration/Automation/03-Comunidade Pixel','course','knowledge.exploration.automation','REGISTRY-2.1.6'),
('knowledge.exploration.automation.library','knowledge.exploration.automation.library','1UvNqI4_ZKw19AImLiLUM6tn_tCEYZMsk','LIFE/03-Knowledge/Exploration/Automation/04-Biblioteca','library','knowledge.exploration.automation','REGISTRY-2.1.6'),
('knowledge.exploration.systems.saas_comunidade_a','knowledge.exploration.systems.saas_comunidade_a','1l1gvGh-Sqr2wEcGBlCdTnFvyicBEiP_y','LIFE/03-Knowledge/Exploration/Systems/SaaS-Comunidade A','course','knowledge.exploration.systems','REGISTRY-2.1.6')
ON CONFLICT (workspace_key) DO NOTHING;
SELECT 'VERIFIED_WORKSPACE_COUNT='||count(*) FROM life.workspace_registry;
COMMIT;