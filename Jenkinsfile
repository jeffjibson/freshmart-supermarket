pipeline {
    agent any

    options {
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '10'))
        disableConcurrentBuilds()
    }

    triggers {
        githubPush()
    }

    parameters {
        choice(
            name: 'DEPLOY_TARGET',
            choices: ['docker-compose', 'kubernetes', 'helm'],
            description: 'Target runtime environment for automated deployment (Task 7)'
        )
        choice(
            name: 'APP_ENV',
            choices: ['staging', 'production'],
            description: 'Target deployment environment'
        )
    }

    environment {
        APP_VERSION = "1.0.${BUILD_NUMBER}"
        BACKEND_IMAGE = "freshmart-backend"
        FRONTEND_IMAGE = "freshmart-frontend"
        K8S_NAMESPACE = "freshmart"
        DOCKER_BUILDKIT = "1"
    }

    stages {
        // Task 3: Declarative Jenkins Pipeline - Checkout & Build Stage
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Build Docker Images') {
            steps {
                echo "Building FreshMart Docker images version ${APP_VERSION}..."
                sh """
                    docker build -t ${BACKEND_IMAGE}:${APP_VERSION} -t ${BACKEND_IMAGE}:latest ./backend
                    docker build -t ${FRONTEND_IMAGE}:${APP_VERSION} -t ${FRONTEND_IMAGE}:latest ./frontend
                """
            }
        }

        // Task 4: Automate Unit and Integration Tests
        stage('Unit Tests') {
            steps {
                echo "Running unit tests inside backend container..."
                sh """
                    docker run --rm \
                        -v "\$(pwd)/backend:/app" \
                        -w /app \
                        ${BACKEND_IMAGE}:${APP_VERSION} \
                        sh -c "pip install --no-cache-dir -r requirements-dev.txt && pytest tests/unit -v --junitxml=/app/junit-unit.xml"
                """
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'backend/junit-unit.xml'
                }
            }
        }

        stage('Integration Tests (PostgreSQL)') {
            steps {
                echo "Running API integration tests against PostgreSQL..."
                sh """
                    docker compose -f docker-compose.test.yml up \
                        --build \
                        --abort-on-container-exit \
                        --exit-code-from integration-tests
                """
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'backend/junit-results.xml'
                    sh 'docker compose -f docker-compose.test.yml down -v || true'
                }
            }
        }

        // Task 5: Integrate Static Application Security Testing (SAST)
        stage('SAST Security Scan') {
            steps {
                echo "Running Bandit (Python SAST), Semgrep, and Trivy vulnerability scans..."
                sh """
                    docker run --rm -v "\$(pwd):/src" -w /src python:3.13-slim sh -c \
                        "pip install --no-cache-dir bandit && bandit -c .bandit -r backend/app -f json -o bandit-report.json && bandit -c .bandit -r backend/app"

                    docker run --rm -v "\$(pwd):/src" returntocorp/semgrep:latest \
                        semgrep --config auto --error --json --output /src/semgrep-report.json /src/backend/app /src/frontend

                    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
                        aquasec/trivy:latest image --exit-code 1 --severity CRITICAL,HIGH --no-progress \
                        ${BACKEND_IMAGE}:${APP_VERSION}
                """
            }
            post {
                always {
                    archiveArtifacts artifacts: 'bandit-report.json,semgrep-report.json', allowEmptyArchive: true
                }
            }
        }

        // Task 7: Automate Zero-Downtime Deployment with Jenkins
        stage('Deploy to System') {
            steps {
                script {
                    echo "Deploying FreshMart v${APP_VERSION} to ${params.APP_ENV} via ${params.DEPLOY_TARGET}..."
                    if (params.DEPLOY_TARGET == 'docker-compose') {
                        sh """
                            APP_VERSION=${APP_VERSION} APP_ENV=${params.APP_ENV} \
                            docker compose up -d --no-deps --build backend frontend
                        """
                    } else if (params.DEPLOY_TARGET == 'kubernetes') {
                        sh """
                            minikube image load ${BACKEND_IMAGE}:${APP_VERSION} || true
                            minikube image load ${FRONTEND_IMAGE}:${APP_VERSION} || true
                            kubectl apply -f k8s/
                            kubectl set image deployment/freshmart-backend backend=${BACKEND_IMAGE}:${APP_VERSION} -n ${K8S_NAMESPACE}
                            kubectl set image deployment/freshmart-frontend frontend=${FRONTEND_IMAGE}:${APP_VERSION} -n ${K8S_NAMESPACE}
                            kubectl rollout status deployment/freshmart-backend -n ${K8S_NAMESPACE} --timeout=120s
                            kubectl rollout status deployment/freshmart-frontend -n ${K8S_NAMESPACE} --timeout=120s
                        """
                    } else if (params.DEPLOY_TARGET == 'helm') {
                        sh """
                            minikube image load ${BACKEND_IMAGE}:${APP_VERSION} || true
                            minikube image load ${FRONTEND_IMAGE}:${APP_VERSION} || true
                            helm upgrade --install freshmart ./helm/freshmart \
                                --namespace ${K8S_NAMESPACE} \
                                --create-namespace \
                                --set backend.image.tag=${APP_VERSION} \
                                --set frontend.image.tag=${APP_VERSION} \
                                --set backend.env.APP_ENV=${params.APP_ENV} \
                                --atomic --wait --timeout 180s
                        """
                    }
                }
            }
        }

        stage('Post-Deploy Smoke Test') {
            steps {
                echo "Verifying deployed FreshMart endpoints..."
                sh """
                    if [ "${params.DEPLOY_TARGET}" = "docker-compose" ]; then
                        for i in \$(seq 1 15); do
                            if curl -fsS http://localhost:8080/ready; then
                                curl -fsS http://localhost:8080/api/branches
                                exit 0
                            fi
                            sleep 2
                        done
                        exit 1
                    else
                        kubectl get pods -n ${K8S_NAMESPACE}
                    fi
                """
            }
        }
    }

    post {
        success {
            echo "FreshMart pipeline succeeded for build ${APP_VERSION}."
        }
        failure {
            echo "FreshMart pipeline failed! Check test or SAST reports."
        }
    }
}
