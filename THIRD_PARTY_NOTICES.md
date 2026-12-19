# Third-party notices

DrishtiRoute's own code is MIT-licensed (see [LICENSE](LICENSE)). This repository does not contain any third-party code. `sam build` installs the packages below from PyPI into the Lambda bundle, which is listed here at the versions in the 19 Dec 2026 build. The versions and licences come from each package's metadata.

| Package | Version | Licence | Why it is bundled |
| --- | --- | --- | --- |
| boto3 | 1.45.5 | Apache-2.0 | Pinned in `src/requirements.txt`; the AWS SDK used for Amazon Location |
| botocore | 1.45.5 | Apache-2.0 | Pinned in `src/requirements.txt` |
| jmespath | 1.1.0 | MIT | Dependency of boto3/botocore |
| s3transfer | 0.19.4 | Apache-2.0 | Dependency of boto3 |
| urllib3 | 2.8.1 | MIT | Dependency of botocore |
| python-dateutil | 4.0.0 | BSD-3-Clause | Dependency of botocore |
| tzdata | 2026.6 | Apache-2.0 | Dependency of python-dateutil |

Development-only tools are not bundled or redistributed: pytest 9.2.0 (MIT), pytest-cov 7.1.0 (MIT) and ruff 0.17.8 (MIT).

## Data

- **Weather data:** by [Open-Meteo.com](https://open-meteo.com/), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The model is ECMWF IFS.
  - The fixture `src/fixtures/archived_fog_2025_12_30.json` contains archived model output from the Open-Meteo Historical Forecast API, retrieved on 2026-12-19.
  - It is model output, not observations.
- **Routing:** live routes come from Amazon Location Service ([data attribution](https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html)). They are used in memory only and are not redistributed.

## NOTICE files reproduced (Apache-2.0 §4(d))

### boto3

```text
boto3
Copyright 2013-2017 Amazon.com, Inc. or its affiliates. All Rights Reserved.
```

### botocore

```text
Botocore
Copyright 2012-2022 Amazon.com, Inc. or its affiliates. All Rights Reserved.

----

Botocore includes vendorized parts of the requests python library for backwards compatibility.

Requests License
================

Copyright 2013 Kenneth Reitz

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.

Botocore includes vendorized parts of the urllib3 library for backwards compatibility.

Urllib3 License
===============

This is the MIT license: http://www.opensource.org/licenses/mit-license.php

Copyright 2008-2011 Andrey Petrov and contributors (see CONTRIBUTORS.txt),
Modifications copyright 2012 Kenneth Reitz.

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.

Bundle of CA Root Certificates
==============================

***** BEGIN LICENSE BLOCK *****
This Source Code Form is subject to the terms of the
Mozilla Public License, v. 2.0. If a copy of the MPL
was not distributed with this file, You can obtain
one at http://mozilla.org/MPL/2.0/.

***** END LICENSE BLOCK *****
```

### s3transfer

```text
s3transfer
Copyright 2016 Amazon.com, Inc. or its affiliates. All Rights Reserved.
```
